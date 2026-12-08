from datetime import date, datetime, time, timedelta

from django.core.paginator import Paginator
from django.db.models import CharField, F, Q, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from django.utils.translation import gettext as _

from economy.models import (
    ConsequenceEpisode,
    LedgerEntry,
    LedgerKind,
    OccurrenceCredit,
    Proposal,
    ProposalType,
    RepairAction,
    RequestStatus,
    RewardRequest,
    SavingsGoalEvent,
    TaskClaim,
)

HISTORY_FILTERS = ("history_child", "history_activity", "history_date", "history_start", "history_end", "history_page")


def history_date_range(params, today):
    preset = params.get("history_date", "any").strip()
    start_input = params.get("history_start", "").strip()
    end_input = params.get("history_end", "").strip()
    start = end = None
    error = ""
    if start_input or end_input or preset == "custom":
        preset = "custom"
        try:
            start = date.fromisoformat(start_input) if start_input else None
            end = date.fromisoformat(end_input) if end_input else None
            if (start and start.year == 1) or (end and end.year == 9999):
                raise ValueError
            if start and end and start > end:
                error = _("From date must not be later than To date.")
        except ValueError:
            error = _("Enter a valid date range.")
    elif preset in ("week", "month"):
        start = today - timedelta(days=6 if preset == "week" else 29)
        end = today
    else:
        preset = "any"
    return preset, start_input, end_input, start, end, error


def activity_filters():
    return {
        "xp": _("XP history"),
        "coins": _("Coin history"),
        "consequences": _("Consequence history"),
        "tasks": _("Tasks"),
        "penalties": _("Penalties"),
        "rewards": _("Rewards"),
        "goals": _("Goals"),
        "gifts": _("Gifts"),
        "scratch": _("Surprise cards"),
        "adjustments": _("Point adjustments"),
    }


def _date_limits(field, *, start, end, zone):
    limits = {}
    if start:
        limits[f"{field}__gte"] = timezone.make_aware(datetime.combine(start, time.min), zone)
    if end:
        limits[f"{field}__lt"] = timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min), zone)
    return limits


def _event_references(kind, query, field, start, end, zone):
    event_date = TruncDate(field, tzinfo=zone)
    timestamp_limits = _date_limits(field, start=start, end=end, zone=zone)
    if kind == "ledger":
        effective_limits = {}
        if start:
            effective_limits["local_date__gte"] = start
        if end:
            effective_limits["local_date__lte"] = end
        if effective_limits:
            query = query.filter(Q(**effective_limits) | Q(local_date__isnull=True, **timestamp_limits))
        event_date = Coalesce("local_date", event_date)
    else:
        query = query.filter(**timestamp_limits)
    return query.order_by().annotate(
        _event_id=F("pk"), _event_time=F(field), _event_day=event_date,
        _event_kind=Value(kind, output_field=CharField()),
    ).values_list("_event_id", "_event_time", "_event_day", "_event_kind")


def _history_sources(child_ids, activity):
    ledger = LedgerEntry.objects.filter(child_id__in=child_ids).select_related(
        "child", "actor", "reversal", "reverses", "real_redemption__decided_by",
    )
    ledger_kinds = {
        "tasks": [LedgerKind.TASK, LedgerKind.ASSIGNED_TASK],
        "rewards": [LedgerKind.REWARD],
        "gifts": [LedgerKind.GIFT],
        "scratch": [LedgerKind.LOTTERY],
        "adjustments": [LedgerKind.ADJUSTMENT, LedgerKind.BIRTHDAY, LedgerKind.REFUND],
        "goals": [LedgerKind.SAVINGS_TRANSFER, LedgerKind.SAVINGS_RETURN, LedgerKind.GOAL_COMPLETION],
    }
    if activity in ("consequences", "penalties"):
        ledger = ledger.filter(
            Q(kind=LedgerKind.PENALTY) | Q(kind=LedgerKind.REFUND, reverses__kind=LedgerKind.PENALTY),
        )
    elif activity in ledger_kinds:
        ledger = ledger.filter(kind__in=ledger_kinds[activity])
    sources = {}
    if activity != "xp":
        sources["ledger"] = ledger, "created_at"
    if activity in ("", "xp"):
        sources["xp"] = OccurrenceCredit.objects.filter(child_id__in=child_ids, xp__gt=0).select_related(
            "child", "coin_entry",
        ), "created_at"
    if activity in ("", "consequences", "penalties"):
        episodes = ConsequenceEpisode.objects.filter(child_id__in=child_ids).select_related("child")
        repairs = RepairAction.objects.filter(episode__child_id__in=child_ids).select_related("episode__child")
        sources.update({
            "episode": (episodes, "created_at"),
            "warning": (episodes.filter(warned_at__isnull=False), "warned_at"),
            "repair_proposed": (repairs, "proposed_at"),
            "repair_completed": (repairs.filter(completed_at__isnull=False), "completed_at"),
        })
    if activity in ("", "rewards"):
        sources["reward_decision"] = RewardRequest.objects.filter(
            child_id__in=child_ids, status=RequestStatus.REJECTED, decided_at__isnull=False,
        ).select_related("child", "decided_by"), "decided_at"
    if activity in ("", "tasks"):
        sources["task_decision"] = TaskClaim.objects.filter(
            child_id__in=child_ids, status=RequestStatus.REJECTED, decided_at__isnull=False,
        ).select_related("child", "decided_by"), "decided_at"
    if activity in ("", "goals", "rewards"):
        proposals = Proposal.objects.filter(
            child_id__in=child_ids, status__in=(RequestStatus.APPROVED, RequestStatus.REJECTED),
            decided_at__isnull=False,
        ).select_related("child", "decided_by")
        if activity:
            proposals = proposals.filter(proposal_type=ProposalType.GOAL if activity == "goals" else ProposalType.REWARD)
        sources["proposal_decision"] = proposals, "decided_at"
    if activity in ("", "goals"):
        sources["goal_event"] = SavingsGoalEvent.objects.filter(goal__child_id__in=child_ids).select_related(
            "goal__child", "actor",
        ), "created_at"
    return sources


def history_page(child_ids, activity, page_number, start, end):
    """Page lightweight event references in SQL before loading display objects."""
    if not child_ids:
        return Paginator([], 10).get_page(page_number)
    zone = timezone.get_current_timezone()
    sources = _history_sources(child_ids, activity)
    references = [
        _event_references(kind, query, field, start, end, zone)
        for kind, (query, field) in sources.items()
    ]
    ordered = references[0].union(*references[1:], all=True).order_by(
        "-_event_day", "-_event_time", "-_event_id", "_event_kind",
    )
    page = Paginator(ordered, 10).get_page(page_number)
    rows = list(page.object_list)
    ids_by_kind = {}
    for pk, _, _, kind in rows:
        ids_by_kind.setdefault(kind, []).append(pk)
    entries = {kind: sources[kind][0].in_bulk(ids) for kind, ids in ids_by_kind.items()}
    page.object_list = []
    for pk, timestamp, local_day, kind in rows:
        entry = entries[kind].get(pk)
        if entry is None:
            continue
        entry.history_type = kind
        entry.history_timestamp = timestamp
        entry.history_day = local_day
        if kind == "ledger":
            entry.history_day_changed = local_day != timezone.localdate(timestamp, timezone=zone)
            entry.history_original = entry.reverses if entry.reverses_id and entry.reverses.child_id == entry.child_id else None
        elif kind == "goal_event":
            entry.child = entry.goal.child
        elif kind in ("episode", "warning"):
            entry.history_episode = entry
        elif kind.startswith("repair_"):
            entry.child = entry.episode.child
            entry.history_episode = entry.episode
        page.object_list.append(entry)
    return page
