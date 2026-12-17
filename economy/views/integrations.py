import hashlib
import re
import secrets
from datetime import timedelta

from django import forms
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from economy.auth import parent_account_required
from economy.forms import StyledFormMixin
from economy.models import AttemptCounter, PendingRequestsToken, SecurityAuditEvent
from economy.rate_limit import register_attempt
from economy.views.parent_dashboard import pending_requests_for_scope

TOKEN_FORMAT = re.compile(r"(?i:Bearer) (kk_[A-Za-z0-9_-]{43})")
TOKEN_LIFETIME = timedelta(days=90)


def token_digest(secret):
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


@never_cache
@require_http_methods(["GET"])
def pending_requests_api(request):
    match = TOKEN_FORMAT.fullmatch(request.headers.get("Authorization", ""))
    now = timezone.now()
    credential = None
    if match:
        credential = PendingRequestsToken.objects.filter(
            digest=token_digest(match[1]), revoked_at__isnull=True, expires_at__gt=now,
            created_by__is_active=True, created_by__is_staff=True,
            created_by__caregiver_profile__isnull=True,
        ).only("pk").first()
    if credential is None:
        return JsonResponse(
            {"error": "unauthorized"}, status=401, headers={"WWW-Authenticate": "Bearer"},
        )
    if not register_attempt(
        AttemptCounter.Scope.PENDING_API_TOKEN, str(credential.pk),
        window_seconds=60, limit=60, now=now,
    ):
        return JsonResponse(
            {"error": "rate_limited"}, status=429,
            headers={"Retry-After": str(60 - int(now.timestamp()) % 60)},
        )
    return JsonResponse({"pending_count": len(pending_requests_for_scope())})


class TokenForm(StyledFormMixin, forms.Form):
    label = forms.CharField(label=_("Token name"), max_length=80)


@never_cache
@parent_account_required
@require_http_methods(["GET", "POST"])
def parent_integration_tokens(request):
    if not request.user.is_staff:
        raise Http404
    form = TokenForm(request.POST if request.method == "POST" else None)
    secret = None
    if request.method == "POST" and form.is_valid():
        secret = "kk_" + secrets.token_urlsafe(32)
        with transaction.atomic():
            credential = PendingRequestsToken.objects.create(
                label=form.cleaned_data["label"], digest=token_digest(secret),
                created_by=request.user, expires_at=timezone.now() + TOKEN_LIFETIME,
            )
            SecurityAuditEvent.objects.create(
                actor=request.user, action=SecurityAuditEvent.Action.INTEGRATION_TOKEN_CREATED,
                detail=str(credential.pk),
            )
        form = TokenForm()
    return render(request, "economy/integration_tokens.html", {
        "form": form,
        "secret": secret,
        "tokens": PendingRequestsToken.objects.order_by("-pk"),
        "now": timezone.now(),
    })


@never_cache
@parent_account_required
@require_POST
def parent_revoke_integration_token(request, token_id):
    if not request.user.is_staff:
        raise Http404
    credential = get_object_or_404(PendingRequestsToken, pk=token_id)
    with transaction.atomic():
        updated = PendingRequestsToken.objects.filter(pk=credential.pk, revoked_at__isnull=True).update(
            revoked_at=timezone.now(),
        )
        if updated:
            SecurityAuditEvent.objects.create(
                actor=request.user, action=SecurityAuditEvent.Action.INTEGRATION_TOKEN_REVOKED,
                detail=str(credential.pk),
            )
    return redirect("parent_integration_tokens")
