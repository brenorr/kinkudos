import json

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from economy.auth import child_required, current_caregiver, current_device, parent_required
from economy.models import (
    CHILD_PUSH_SUBSCRIPTION_LIMIT,
    PARENT_PUSH_SUBSCRIPTION_LIMIT,
    PUSH_ENDPOINT_MAX_LENGTH,
    DeviceToken,
    PushSubscription,
    validate_push_subscription_data,
)


def _push_payload(request):
    try:
        payload = json.loads(request.body)
        if not isinstance(payload, dict):
            raise ValueError
        keys = payload["keys"]
        if not isinstance(keys, dict):
            raise ValueError
        endpoint, p256dh, auth = validate_push_subscription_data(
            payload["endpoint"],
            keys["p256dh"],
            keys["auth"],
        )
    except (KeyError, TypeError, ValueError, UnicodeDecodeError, ValidationError):
        return None
    return endpoint, p256dh, auth


def _endpoint(request):
    try:
        endpoint = json.loads(request.body)["endpoint"]
    except (KeyError, TypeError, ValueError, UnicodeDecodeError):
        return None
    return endpoint if isinstance(endpoint, str) and 0 < len(endpoint) <= PUSH_ENDPOINT_MAX_LENGTH else None


def _child_device_subscriptions(request):
    subscriptions = PushSubscription.objects.filter(child=request.child)
    device = current_device(request)
    if device is None and not settings.DEVICE_PAIRING_REQUIRED:
        return subscriptions.filter(device__created_by__isnull=True, device__revoked_at__isnull=True)
    return subscriptions.filter(device=device)


@parent_required
@require_POST
def push_status(request):
    if current_caregiver(request) is not None:
        return JsonResponse({"ok": False}, status=403)
    endpoint = _endpoint(request)
    if endpoint is None:
        return JsonResponse({"ok": False}, status=400)
    return JsonResponse({"enabled": PushSubscription.objects.filter(user=request.user, endpoint=endpoint).exists()})


@child_required
@require_POST
def child_push_status(request):
    endpoint = _endpoint(request)
    if endpoint is None:
        return JsonResponse({"ok": False}, status=400)
    return JsonResponse({"enabled": _child_device_subscriptions(request).filter(endpoint=endpoint).exists()})


@parent_required
@require_POST
def push_subscribe(request):
    if current_caregiver(request) is not None:
        return JsonResponse({"ok": False}, status=403)
    payload = _push_payload(request)
    if payload is None:
        return JsonResponse({"ok": False}, status=400)
    endpoint, p256dh, auth = payload
    with transaction.atomic():
        existing = PushSubscription.objects.filter(endpoint=endpoint).first()
        if (
            existing is None
            or existing.user_id != request.user.pk
            or existing.child_id is not None
        ) and PushSubscription.objects.filter(user=request.user).count() >= PARENT_PUSH_SUBSCRIPTION_LIMIT:
            return JsonResponse({"ok": False}, status=429)
        PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={
                "user": request.user,
                "child": None,
                "device": None,
                "p256dh": p256dh,
                "auth": auth,
                "user_agent": request.headers.get("User-Agent", "")[:255],
            },
        )
    return JsonResponse({"ok": True})

@parent_required
@require_POST
def push_unsubscribe(request):
    if current_caregiver(request) is not None:
        return JsonResponse({"ok": False}, status=403)
    endpoint = _endpoint(request)
    if endpoint is None:
        return JsonResponse({"ok": False}, status=400)
    PushSubscription.objects.filter(user=request.user, endpoint=endpoint).delete()
    return JsonResponse({"ok": True})

@child_required
@require_POST
def child_push_subscribe(request):
    payload = _push_payload(request)
    if payload is None:
        return JsonResponse({"ok": False}, status=400)
    endpoint, p256dh, auth = payload
    device = current_device(request)
    if device is None and settings.DEVICE_PAIRING_REQUIRED:
        return JsonResponse({"ok": False}, status=403)
    with transaction.atomic():
        existing = PushSubscription.objects.select_related("device").filter(endpoint=endpoint).first()
        if device is None:
            if (
                existing and existing.child_id == request.child.pk and existing.device
                and existing.device.created_by_id is None and existing.device.revoked_at is None
            ):
                device = existing.device
            else:
                device, _unused_token = DeviceToken.issue(created_by=None, label=_("Development device"))
        same_device = (
            existing is not None
            and existing.child_id == request.child.pk
            and existing.device_id == device.pk
        )
        if not same_device and PushSubscription.objects.filter(
            child=request.child,
            device=device,
        ).count() >= CHILD_PUSH_SUBSCRIPTION_LIMIT:
            return JsonResponse({"ok": False}, status=429)
        PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={
                "user": None,
                "child": request.child,
                "device": device,
                "p256dh": p256dh,
                "auth": auth,
                "user_agent": request.headers.get("User-Agent", "")[:255],
            },
        )
    return JsonResponse({"ok": True})

@child_required
@require_POST
def child_push_unsubscribe(request):
    endpoint = _endpoint(request)
    if endpoint is None:
        return JsonResponse({"ok": False}, status=400)
    _child_device_subscriptions(request).filter(endpoint=endpoint).delete()
    return JsonResponse({"ok": True})
