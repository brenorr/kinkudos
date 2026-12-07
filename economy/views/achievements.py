from uuid import uuid4

from django.contrib import messages
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from economy import achievements
from economy.achievement_forms import (
    AchievementClaimForm,
    AchievementDecisionForm,
    EventForm,
    PersonalAchievementForm,
)
from economy.auth import accessible_children_qs, child_required, parent_account_required
from economy.models import Achievement, AchievementClaim, AchievementEvent, AchievementKind, FamilySettings


@child_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def child_achievements(request):
    child = request.child
    form = AchievementClaimForm(child, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data.copy()
        try:
            achievements.submit(child, data.pop("achievement"), **data)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            return redirect("child_achievements")

    achievements.reconcile(child.pk)
    awards = list(child.achievement_awards.select_related("achievement__event"))
    owned = {award.key for award in awards}
    celebration = next((award for award in awards if str(award.pk) == request.GET.get("celebrate")), None)
    progress = []
    events = {}
    for definition in achievements.catalog(child).exclude(kind__in=(AchievementKind.SPECIAL, AchievementKind.COOPERATIVE)):
        earned = achievements.key(definition) in owned
        amount = definition.target if earned else min(definition.target, achievements.progress(child, definition))
        row = {"medal": definition, "amount": amount, "earned": earned}
        if definition.event:
            events.setdefault(definition.event, []).append(row)
        elif not earned:
            progress.append(row)

    editions = []
    for event in sorted(events, key=lambda event: (event.starts_on, event.pk), reverse=True):
        today = timezone.localdate(timezone=achievements.event_zone(event))
        editions.append({
            "event": event, "medals": events[event],
            "upcoming": event.starts_on > today, "ended": event.ends_on < today,
        })
    return render(request, "economy/child_achievements.html", {
        "child": child, "form": form, "can_submit": form.has_available_medals,
        "awards": awards, "celebration": celebration, "progress": progress, "events": editions,
        "claims": child.achievement_claims.select_related("achievement"),
    })


@parent_account_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def parent_achievements(request):
    children = accessible_children_qs(request)
    action = request.POST.get("action")
    event_form = EventForm(request.POST if action == "event" else None, prefix="event", initial={"token": uuid4()})
    personal_form = PersonalAchievementForm(
        children, request.POST if action == "personal" else None, prefix="personal", initial={"token": uuid4()},
    )
    if action == "event" and event_form.is_valid():
        data = event_form.cleaned_data
        with transaction.atomic():
            # Serialize replays of the same publishing form.
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            code = f"event-{data['token']}"
            if not Achievement.objects.filter(code=code).exists():
                event = data["event"]
                if event is None:
                    event = AchievementEvent.objects.create(
                        title=data["event_title"], starts_on=data["starts_on"], ends_on=data["ends_on"],
                        timezone_name=FamilySettings.load().timezone_name or settings.TIME_ZONE,
                    )
                Achievement.objects.create(
                    code=code, title=data["title"], event=event,
                    kind=data["kind"], target=data["target"], reward=data["reward"],
                )
                for child_id in children.values_list("pk", flat=True):
                    achievements.schedule_reconcile(child_id)
        messages.success(request, _("Event medal published."))
        return redirect("parent_achievements")
    if action == "personal" and personal_form.is_valid():
        data = personal_form.cleaned_data
        with transaction.atomic():
            child = children.select_for_update().get(pk=data["child"].pk)
            definition, created = Achievement.objects.get_or_create(
                code=f"personal-{data['token']}", version=1,
                defaults={
                    "title": data["title"], "description": data["description"], "child": child,
                    "kind": AchievementKind.SPECIAL, "reward": data["reward"],
                },
            )
            if definition.child_id != child.pk:
                personal_form.add_error(None, _("Reload the page to propose another achievement."))
            else:
                if created:
                    achievements.submit(child, definition, note=data["note"])
                claim = child.achievement_claims.get(achievement=definition)
                return redirect("parent_achievement_decision", claim_id=claim.pk)

    return render(request, "economy/parent_achievements.html", {
        "event_form": event_form, "personal_form": personal_form,
        "events": AchievementEvent.objects.prefetch_related("medals"),
        "claims": AchievementClaim.objects.filter(child__in=children).select_related("child", "achievement"),
    })


@parent_account_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def parent_achievement_decision(request, claim_id):
    claim = get_object_or_404(
        AchievementClaim.objects.filter(child__in=accessible_children_qs(request)).select_related(
            "child", "achievement", "mission", "chapter__chapter", "story",
        ),
        pk=claim_id,
    )
    form = AchievementDecisionForm(
        request.POST if request.method == "POST" else None, initial={"revision": claim.revision},
    )
    if request.method == "POST" and form.is_valid():
        try:
            achievements.decide(claim.pk, request.user, **form.cleaned_data)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            return redirect("parent_achievement_decision", claim_id=claim.pk)

    return render(request, "economy/achievement_decision.html", {"claim": claim, "form": form})
