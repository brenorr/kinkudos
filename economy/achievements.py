from datetime import datetime, time
from functools import partial
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import CharField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Cast, Concat
from django.utils import timezone
from django.utils.translation import gettext as _

from economy import progression
from economy.models import (
    Achievement,
    AchievementAward,
    AchievementClaim,
    AchievementKind,
    CampaignRunStatus,
    CaregiverProfile,
    ChapterCompanion,
    ChapterCompletion,
    ChildProfile,
    FamilySettings,
    GuardianMessageKind,
    MissionKind,
    MissionStatus,
    OccurrenceCredit,
    RequestStatus,
    SkillPractice,
    StoryStatus,
    UnlockGrant,
    UnlockKind,
)


def catalog(child):
    latest = Achievement.objects.filter(code=OuterRef("code")).order_by("-version").values("pk")[:1]
    return Achievement.objects.filter(Q(child=None) | Q(child=child), pk=Subquery(latest)).select_related("event")


def key(definition):
    return f"{definition.event_id or 0}:{definition.code}"


def event_zone(event):
    try:
        return ZoneInfo(event.timezone_name or FamilySettings.load().timezone_name or settings.TIME_ZONE)
    except ZoneInfoNotFoundError:
        return ZoneInfo(settings.TIME_ZONE)


def _event_window(event):
    zone = event_zone(event)
    return (
        datetime.combine(event.starts_on, time.min, zone),
        datetime.combine(event.ends_on, time.max, zone),
    )


def credited_missions(child):
    return child.missions.filter(status=MissionStatus.COMPLETED).annotate(
        credit_key_value=Concat(Value("mission:"), Cast("pk", CharField())),
    ).filter(credit_key_value__in=OccurrenceCredit.objects.filter(child=child).values("occurrence_key"))


def progress(child, definition):
    kind = definition.kind
    event = definition.event
    if kind == AchievementKind.MISSIONS:
        rows = credited_missions(child)
        if event:
            rows = rows.filter(local_date__range=(event.starts_on, event.ends_on))
    elif kind == AchievementKind.CHAPTERS:
        rows = ChapterCompletion.objects.filter(run__child=child)
        if event:
            start, end = _event_window(event)
            rows = rows.filter(completed_at__gte=start, completed_at__lte=end)
    elif kind == AchievementKind.CAMPAIGNS:
        rows = child.campaign_runs.filter(status=CampaignRunStatus.FINISHED)
    elif kind == AchievementKind.PET:
        rows = ChapterCompanion.objects.filter(run__child=child, completion__isnull=False)
    elif kind == AchievementKind.COLLECTION:
        rows = child.unlock_grants.filter(unlock__kind=UnlockKind.COSMETIC)
    elif kind == AchievementKind.SKILL:
        rows = SkillPractice.objects.filter(credit__child=child, skill=definition.skill)
    elif kind == AchievementKind.LEVEL:
        return progression.calculate_progress(progression.xp_total(child), FamilySettings.load().xp_curve_factor).level
    else:
        return 0
    return rows.count()


def _grant(child, definition, reference):
    award, created = AchievementAward.objects.get_or_create(
        child=child, key=key(definition), defaults={"achievement": definition, "reference": reference},
    )
    if created and definition.reward_id:
        UnlockGrant.objects.get_or_create(
            child=child, unlock_id=definition.reward_id, defaults={"achievement_award": award},
        )
    return award, created


@transaction.atomic
def reconcile(child_id):
    child = ChildProfile.objects.select_for_update().filter(pk=child_id, is_active=True).first()
    if not child:
        return
    owned = set(child.achievement_awards.values_list("key", flat=True))
    definitions = catalog(child).exclude(kind__in=(AchievementKind.COOPERATIVE, AchievementKind.SPECIAL))
    # Evaluate the inventory after rewards from the other medals have been granted.
    for definition in sorted(definitions, key=lambda medal: medal.kind == AchievementKind.COLLECTION):
        if key(definition) not in owned:
            amount = progress(child, definition)
            if amount >= definition.target:
                _grant(child, definition, {"count": amount})
                owned.add(key(definition))


def schedule_reconcile(child_id):
    transaction.on_commit(partial(reconcile, child_id), robust=True)


def _check_evidence(child, definition, mission, chapter, story):
    if definition.kind == AchievementKind.COOPERATIVE:
        if not mission or mission.mission_kind != MissionKind.COOPERATIVE or not mission.cooperative_participants.strip():
            raise ValidationError(_("Choose a completed cooperative mission with participants recorded."))
    if sum(item is not None for item in (mission, chapter, story)) > 1:
        raise ValidationError(_("Choose only one source of evidence."))
    if (
        (mission is not None and not credited_missions(child).filter(pk=mission.pk).exists())
        or (chapter is not None and chapter.run.child_id != child.pk)
        or (story is not None and (story.child_id != child.pk or story.status != StoryStatus.FINISHED))
    ):
        raise ValidationError(_("Choose completed evidence for this child."))


@transaction.atomic
def submit(child, definition, *, note, mission=None, chapter=None, story=None):
    from economy.push import notify_achievement_claim

    if not definition.needs_review or definition.child_id not in (None, child.pk):
        raise ValidationError(_("Choose an achievement that requires review."))
    ChildProfile.objects.select_for_update().get(pk=child.pk, is_active=True)
    claim = child.achievement_claims.filter(achievement=definition).first()
    if claim and claim.status != RequestStatus.NEEDS_CHANGES:
        return claim
    if child.achievement_awards.filter(key=key(definition)).exists():
        raise ValidationError(_("This medal has already been earned."))
    _check_evidence(child, definition, mission, chapter, story)
    details = {"note": note, "mission": mission, "chapter": chapter, "story": story}
    if claim:
        for field, value in details.items():
            setattr(claim, field, value)
        claim.status = RequestStatus.PENDING
        claim.submitted_at = timezone.now()
        claim.revision += 1
        claim.save(update_fields=[*details, "status", "submitted_at", "revision"])
    else:
        claim = child.achievement_claims.create(achievement=definition, **details)
    transaction.on_commit(partial(notify_achievement_claim, claim.pk, claim.revision), robust=True)
    return claim


@transaction.atomic
def decide(claim_id, actor, action, revision, feedback="", praise=""):
    from economy.consequences import send_guardian_message
    from economy.push import notify_achievement_decision

    child_id = AchievementClaim.objects.values_list("child_id", flat=True).get(pk=claim_id)
    ChildProfile.objects.select_for_update().get(pk=child_id, is_active=True)
    if not actor.is_active or CaregiverProfile.objects.filter(user=actor).exists():
        raise ValidationError(_("Only a guardian with a full account can review achievements."))
    claim = AchievementClaim.objects.select_related("child", "achievement", "mission", "chapter__run", "story").get(pk=claim_id)
    if claim.status != RequestStatus.PENDING or claim.revision != revision:
        return claim
    if not claim.achievement.needs_review or claim.achievement.child_id not in (None, claim.child_id):
        raise ValidationError(_("Choose an achievement that requires review."))
    _check_evidence(claim.child, claim.achievement, claim.mission, claim.chapter, claim.story)
    if action == "approve":
        _award, created = _grant(claim.child, claim.achievement, {
            "claim": claim.pk, "mission": claim.mission_id, "chapter": claim.chapter_id, "story": claim.story_id,
        })
        if created and claim.achievement.reward_id:
            schedule_reconcile(claim.child_id)
        if created and praise:
            send_guardian_message(
                child=claim.child, actor=actor, text=praise, kind=GuardianMessageKind.PRAISE, mission=claim.mission,
                token=uuid5(NAMESPACE_URL, f"kinkudos:achievement:{claim.pk}"),
            )
    claim.status = {"approve": RequestStatus.APPROVED, "reject": RequestStatus.REJECTED,
                    "revise": RequestStatus.NEEDS_CHANGES}[action]
    claim.feedback = feedback
    claim.decided_by = actor
    claim.save(update_fields=["status", "feedback", "decided_by"])
    transaction.on_commit(partial(notify_achievement_decision, claim.pk, claim.revision), robust=True)
    return claim
