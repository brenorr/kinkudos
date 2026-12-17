import hashlib
import json
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import (
    get_user_model,
)
from django.core.paginator import Paginator
from django.db.models import Q, Sum, Value
from django.db.models.functions import Coalesce
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from economy.auth import (
    accessible_children_qs,
    current_caregiver,
    current_device,
    parent_required,
)
from economy.email_config import public_smtp_config
from economy.forms import (
    AssignmentCalendarForm,
    BackupSettingsForm,
    ChildAccountForm,
    ChildEditForm,
    FamilyPreferencesForm,
    NetworkAccessForm,
    ParentAccountForm,
    ParentEditForm,
    PenaltyForm,
    RealShopSettingsForm,
    RewardForm,
    SmtpSettingsForm,
    TaskForm,
    XPCurveForm,
)
from economy.guardians import available_help
from economy.lottery import (
    lottery_state,
)
from economy.models import (
    AchievementClaim,
    AssignedTask,
    AssignedTaskStatus,
    BackupAuditEvent,
    BehaviorCategory,
    BirthDateChangeRequest,
    ChildProfile,
    DeviceToken,
    FamilySettings,
    FeedbackReport,
    FeedbackStatus,
    FeedbackType,
    GoalActivityType,
    GoalCompletionRequest,
    GoalMode,
    GoalStatus,
    LedgerKind,
    LevelUnlock,
    MissionHelpRequest,
    PenaltyTemplate,
    Proposal,
    ProposalType,
    RequestStatus,
    Reward,
    RewardRequest,
    SavingsGoal,
    Task,
    TaskClaim,
)
from economy.net import client_ip
from economy.parent_history import HISTORY_FILTERS, activity_filters, history_date_range, history_page
from economy.parent_summary import (
    ROUTINE_PERIOD_DAYS,
    SummaryFilterForm,
    daily_activity,
    outstanding_deliveries,
    routine_activity,
    weekly_activity,
)
from economy.services import (
    unavailable_assignment_task_ids,
)
from economy.shops import reward_budget_status, shop_day
from economy.views.caregiver import caregiver_settings_context


def _pending_request_items(goals_by_child, *, child_ids=None, include_achievements=True):
    pending_requests = []
    child_filter = {"child_id__in": child_ids} if child_ids is not None else {}
    pending_claims = list(
        TaskClaim.objects.filter(
            status=RequestStatus.PENDING,
            child__is_active=True,
            **child_filter,
        )
        .select_related("child", "task")
        .order_by("submitted_at", "pk")
    )
    pending_rewards = list(
        RewardRequest.objects.filter(
            status=RequestStatus.PENDING,
            child__is_active=True,
            **child_filter,
        )
        .select_related("child", "reward")
        .order_by("submitted_at", "pk")
    )
    pending_proposals = list(
        Proposal.objects.filter(
            status=RequestStatus.PENDING,
            child__is_active=True,
            **child_filter,
        )
        .select_related("child")
        .order_by("created_at", "pk")
    )
    for proposal in pending_proposals:
        proposal.replaces_current_goal = bool(
            proposal.proposal_type == ProposalType.GOAL
            and proposal.goal_mode == GoalMode.AVAILABLE
            and any(
                goal.status == GoalStatus.ACTIVE and goal.mode == GoalMode.AVAILABLE
                for goal in goals_by_child.get(proposal.child_id, [])
            )
        )
    pending_goal_completions = list(
        GoalCompletionRequest.objects.filter(
            status=RequestStatus.PENDING,
            goal__child__is_active=True,
            **({"goal__child_id__in": child_ids} if child_ids is not None else {}),
        )
        .select_related("goal", "goal__child")
        .order_by("requested_at", "pk")
    )
    goals_by_id = {
        goal.pk: goal
        for goals in goals_by_child.values()
        for goal in goals
    }
    for completion in pending_goal_completions:
        if completion.goal_id in goals_by_id:
            completion.goal = goals_by_id[completion.goal_id]
    pending_birth_date_changes = list(
        BirthDateChangeRequest.objects.filter(
            status=RequestStatus.PENDING,
            child__is_active=True,
            **({"child_id__in": child_ids} if child_ids is not None else {}),
        )
        .select_related("child")
        .order_by("requested_at", "pk")
    )
    for claim in pending_claims:
        pending_requests.append(
            {
                "kind": "task",
                "child": claim.child,
                "claim": claim,
                "submitted_at": claim.submitted_at,
            }
        )
    for reward_request in pending_rewards:
        pending_requests.append(
            {
                "kind": "reward",
                "child": reward_request.child,
                "reward_request": reward_request,
                "submitted_at": reward_request.submitted_at,
            }
        )
    for proposal in pending_proposals:
        pending_requests.append(
            {
                "kind": "proposal",
                "child": proposal.child,
                "proposal": proposal,
                "submitted_at": proposal.created_at,
            }
        )
    for completion in pending_goal_completions:
        pending_requests.append(
            {
                "kind": "goal",
                "child": completion.goal.child,
                "completion": completion,
                "submitted_at": completion.requested_at,
            }
        )
    for change in pending_birth_date_changes:
        pending_requests.append(
            {
                "kind": "birthday",
                "child": change.child,
                "change": change,
                "submitted_at": change.requested_at,
            }
        )
    if include_achievements:
        claims = AchievementClaim.objects.filter(
            status=RequestStatus.PENDING, child__is_active=True, **child_filter,
        ).select_related("child", "achievement")
        pending_requests.extend({
            "kind": "achievement", "child": claim.child,
            "achievement_claim": claim, "submitted_at": claim.submitted_at,
        } for claim in claims)
    pending_requests.sort(
        key=lambda item: (item["submitted_at"], item["kind"]),
    )
    return pending_requests

def _pending_request_revision(pending_requests):
    """Return a stable fingerprint for the rendered pending-request state."""

    state = []
    for item in pending_requests:
        child = item["child"]
        common = [
            item["kind"],
            child.pk,
            child.name,
            child.avatar.name if child.avatar else "",
            item["submitted_at"],
        ]
        if item["kind"] == "task":
            claim = item["claim"]
            state.append(
                [
                    *common,
                    claim.pk,
                    claim.status,
                    claim.task_title,
                    claim.reward_snapshot,
                    claim.photo_bonus_snapshot,
                    claim.evidence_image.name if claim.evidence_image else "",
                    claim.evidence_thumbnail.name if claim.evidence_thumbnail else "",
                ]
            )
        elif item["kind"] == "reward":
            reward_request = item["reward_request"]
            state.append(
                [
                    *common,
                    reward_request.pk,
                    reward_request.status,
                    reward_request.reward_title,
                    reward_request.cost_snapshot,
                ]
            )
        elif item["kind"] == "proposal":
            proposal = item["proposal"]
            state.append(
                [
                    *common,
                    proposal.pk,
                    proposal.status,
                    proposal.proposal_type,
                    proposal.title,
                    proposal.suggested_cost,
                    proposal.goal_mode,
                    proposal.replaces_current_goal,
                ]
            )
        elif item["kind"] == "goal":
            completion = item["completion"]
            goal = completion.goal
            state.append(
                [
                    *common,
                    completion.pk,
                    completion.status,
                    goal.pk,
                    goal.title,
                    goal.mode,
                    goal.progress_amount,
                    goal.target_amount,
                ]
            )
        elif item["kind"] == "achievement":
            claim = item["achievement_claim"]
            state.append([*common, claim.pk, claim.revision, claim.achievement.display_title])
        else:
            change = item["change"]
            state.append(
                [
                    *common,
                    change.pk,
                    change.status,
                    change.previous_birth_date,
                    change.requested_birth_date,
                ]
            )
    canonical = json.dumps(
        {"count": len(pending_requests), "items": state},
        default=str,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def pending_requests_for_scope(request=None):
    children = list(accessible_children_qs(request) if request is not None else ChildProfile.objects.filter(is_active=True))
    child_ids = [child.pk for child in children]
    goals = list(
        SavingsGoal.objects.filter(child__is_active=True, child_id__in=child_ids)
        .select_related("child")
        .annotate(
            _saved_amount=Coalesce(
                Sum(
                    "contributions__amount",
                    filter=Q(contributions__state="active"),
                ),
                Value(0),
            )
        )
    )
    goals_by_child = {child.pk: [] for child in children}
    for goal in goals:
        goals_by_child.setdefault(goal.child_id, []).append(goal)
    return _pending_request_items(
        goals_by_child, child_ids=child_ids, include_achievements=getattr(request, "caregiver", None) is None,
    )


def _parent_pending_state_data(request=None):
    pending_requests = pending_requests_for_scope(request)
    return pending_requests, _pending_request_revision(pending_requests)

def _pending_requests_fragment(request, pending_requests, pending_revision):
    return render_to_string(
        "economy/includes/pending_requests.html",
        {
            "pending_requests": pending_requests,
            "pending_count": len(pending_requests),
            "pending_revision": pending_revision,
            "is_caregiver": getattr(request, "caregiver", None) is not None,
        },
        request=request,
    )

@parent_required
@require_GET
def parent_pending_state(request):
    pending_requests, pending_revision = _parent_pending_state_data(request)
    etag = f'"{pending_revision}"'
    response_headers = {
        "Cache-Control": "private, no-store",
        "Vary": "Cookie",
        "ETag": etag,
    }
    supplied_etags = {
        value.strip()
        for value in request.headers.get("If-None-Match", "").split(",")
    }
    if etag in supplied_etags or pending_revision in supplied_etags:
        response = HttpResponse(status=304)
    else:
        response = JsonResponse(
            {
                "count": len(pending_requests),
                "revision": pending_revision,
                "html": _pending_requests_fragment(
                    request,
                    pending_requests,
                    pending_revision,
                ),
            }
        )
    for header, value in response_headers.items():
        response[header] = value
    return response

@parent_required
def parent_dashboard(request):
    caregiver = current_caregiver(request)
    is_caregiver = caregiver is not None
    children = list(accessible_children_qs(request))
    child_ids = [child.pk for child in children]
    for child in children:
        child.open_consequence_episodes = list(child.consequence_episodes.filter(debit__isnull=True)[:10])
    today = timezone.localdate()
    history_date, history_custom_start, history_custom_end, history_start, history_end, history_date_error = (
        history_date_range(request.GET, today)
    )
    all_goals = list(
        SavingsGoal.objects.filter(child__is_active=True, child_id__in=child_ids or [-1])
        .select_related("child")
        .annotate(
            _saved_amount=Coalesce(
                Sum(
                    "contributions__amount",
                    filter=Q(contributions__state="active"),
                ),
                Value(0),
            )
        )
    )
    pending_goal_completions = list(
        GoalCompletionRequest.objects.filter(
            status=RequestStatus.PENDING,
            goal__child__is_active=True,
            goal__child_id__in=child_ids or [-1],
        ).select_related("goal", "goal__child")
    )
    pending_goal_ids = {item.goal_id for item in pending_goal_completions}
    goals_by_child = {child.pk: [] for child in children}
    for goal in all_goals:
        goal.has_pending_completion = goal.pk in pending_goal_ids
        goals_by_child.setdefault(goal.child_id, []).append(goal)
    for child in children:
        child.dashboard_goals = [
            goal
            for goal in goals_by_child.get(child.pk, [])
            if goal.status == GoalStatus.ACTIVE
        ]
        child.saved_total = sum(goal.saved_amount for goal in child.dashboard_goals)
        child.goal_summary = None
        if child.dashboard_goals:
            child.goal_summary = next(
                (
                    goal
                    for goal in child.dashboard_goals
                    if goal.has_pending_completion and goal.is_reached
                ),
                None,
            )
            if child.goal_summary is None:
                child.goal_summary = next(
                    (
                        goal
                        for goal in child.dashboard_goals
                        if goal.mode == GoalMode.AVAILABLE
                    ),
                    None,
                )
            if child.goal_summary is None:
                saved_goals = [
                    goal
                    for goal in child.dashboard_goals
                    if goal.mode == GoalMode.SAVED
                ]
                child.goal_summary = min(
                    saved_goals or child.dashboard_goals,
                    key=lambda goal: goal.target_amount - goal.saved_amount,
                )
            child.additional_goal_count = max(len(child.dashboard_goals) - 1, 0)
    for child in children:
        child_lottery = lottery_state(child)
        child.lottery_tickets_used = child_lottery["tickets_used"]
        child.lottery_tickets_remaining = child_lottery["tickets_remaining"]
        child.lottery_ticket_open = bool(child_lottery["open_ticket"])
        child.lottery_feature_enabled = child_lottery["feature_enabled"]
        child.lottery_weekly_limit = child_lottery["weekly_limit"]
        child.assignment_unavailable_task_ids = unavailable_assignment_task_ids(child)
        child.saved_assignment_presets = list(child.assignment_presets.all())
        child.assignment_batches = list(
            child.assigned_task_batches.filter(assigned_on=today)
            .select_related("assigned_by")
            .prefetch_related("items__task", "items__cancelled_by")
        )
        for batch in child.assignment_batches:
            batch.has_pending_items = any(
                item.status in (AssignedTaskStatus.PENDING, AssignedTaskStatus.SUBMITTED)
                for item in batch.items.all()
            )
    history_children = list(accessible_children_qs(request).order_by("name"))
    feedback_status = request.GET.get("feedback_status", "active").strip()
    feedback_type = request.GET.get("feedback_type", "").strip()
    feedback_query = FeedbackReport.objects.select_related("parent", "child")
    if is_caregiver:
        feedback_query = feedback_query.filter(child_id__in=child_ids or [-1])
    if feedback_status == "active":
        feedback_query = feedback_query.exclude(status=FeedbackStatus.RESOLVED)
    elif feedback_status in FeedbackStatus.values:
        feedback_query = feedback_query.filter(status=feedback_status)
    else:
        feedback_status = ""
    if feedback_type in FeedbackType.values:
        feedback_query = feedback_query.filter(report_type=feedback_type)
    else:
        feedback_type = ""
    feedback_page = Paginator(feedback_query, 20).get_page(
        request.GET.get("feedback_page", 1)
    )
    history_child_id = request.GET.get("history_child", "").strip()
    history_activity = request.GET.get("history_activity", "").strip()
    history_options = activity_filters()
    if history_activity not in history_options:
        history_activity = ""
    history_children_by_id = {str(child.pk): child for child in history_children}
    history_child_error = history_child_id and history_child_id not in history_children_by_id
    history_child_ids = child_ids
    if history_child_error or history_date_error:
        history_child_ids = []
    elif history_child_id:
        history_child_ids = [history_children_by_id[history_child_id].pk]
    ledger_page = history_page(
        history_child_ids, history_activity, request.GET.get("history_page", 1), history_start, history_end,
    )
    reward_source_ids = [
        entry.source_id for entry in ledger_page if entry.history_type == "ledger"
        and entry.kind == LedgerKind.REWARD and entry.source_type in ("", "reward_request") and entry.source_id
    ]
    reward_decisions = {
        (order.pk, order.child_id): order for order in RewardRequest.objects.filter(
            pk__in=reward_source_ids, child_id__in=history_child_ids, status=RequestStatus.APPROVED,
        ).select_related("decided_by")
    }
    task_source_ids = [
        entry.source_id
        for entry in ledger_page.object_list
        if (
            entry.history_type == "ledger"
            and entry.kind == LedgerKind.TASK
            and entry.source_id
        )
    ]
    history_claims = {
        (claim.pk, claim.child_id): claim
        for claim in TaskClaim.objects.filter(pk__in=task_source_ids).select_related(
            "decided_by"
        )
    }
    occurrence_claims = {
        (claim.occurrence_id, claim.child_id): claim
        for claim in TaskClaim.objects.filter(occurrence_id__in=[
            entry.source_id for entry in ledger_page.object_list
            if entry.history_type == "ledger" and entry.source_type == "occurrence"
        ]).select_related("decided_by")
    }
    assigned_task_source_ids = [
        entry.source_id
        for entry in ledger_page.object_list
        if (
            entry.history_type == "ledger"
            and entry.kind == LedgerKind.ASSIGNED_TASK
            and entry.source_id
        )
    ]
    history_assigned_tasks = {
        (item.pk, item.batch.child_id): item
        for item in AssignedTask.objects.filter(pk__in=assigned_task_source_ids).select_related(
            "batch__assigned_by"
        )
    }
    for entry in ledger_page.object_list:
        if entry.history_type == "ledger":
            entry.reward_request = None
            if entry.kind == LedgerKind.REWARD:
                order = getattr(entry, "real_redemption", None)
                if order and order.child_id == entry.child_id:
                    entry.reward_request = order
                else:
                    entry.reward_request = reward_decisions.get((entry.source_id, entry.child_id))
            entry.task_claim = (
                history_claims.get((entry.source_id, entry.child_id))
                if entry.kind == LedgerKind.TASK and entry.source_type in ("", "task_claim")
                else None
            )
            if entry.source_type == "occurrence":
                entry.task_claim = occurrence_claims.get((entry.source_id, entry.child_id))
            entry.assigned_task = history_assigned_tasks.get((entry.source_id, entry.child_id))
            actor = entry.actor
            actor_label = ""
            if entry.kind == LedgerKind.TASK:
                if entry.task_claim:
                    actor = entry.task_claim.decided_by or actor
                actor_label = _("Approved by")
            elif entry.kind == LedgerKind.REWARD and entry.reward_request:
                actor = entry.reward_request.decided_by or actor
                actor_label = _("Approved by")
            elif entry.kind == LedgerKind.ASSIGNED_TASK and entry.assigned_task:
                actor = entry.assigned_task.batch.assigned_by
                actor_label = _("Assigned by")
            elif entry.kind == LedgerKind.PENALTY:
                actor_label = _("Added by")
            elif entry.kind == LedgerKind.REFUND:
                actor_label = _("Reversed by")
            elif entry.kind == LedgerKind.ADJUSTMENT:
                actor_label = _("Adjusted by")
            elif entry.kind == LedgerKind.SAVINGS_RETURN:
                actor_label = _("Returned by")
            elif entry.kind in {LedgerKind.SAVINGS_TRANSFER, LedgerKind.GOAL_COMPLETION}:
                actor_label = _("Added by") if entry.kind == LedgerKind.SAVINGS_TRANSFER else _("Approved by")
            entry.history_actor = actor
            entry.history_actor_label = actor_label if actor else ""
        elif entry.history_type == "proposal_decision":
            entry.history_actor_label = _("Approved by") if entry.status == RequestStatus.APPROVED else _("Rejected by")
        elif entry.history_type == "goal_event":
            entry.history_actor_label = {
                GoalActivityType.CREATED: _("Added by"),
                GoalActivityType.CLOSED: _("Deleted by"),
                GoalActivityType.RETURNED: _("Returned by"),
                GoalActivityType.CURRENT_CHANGED: _("Adjusted by"),
                GoalActivityType.MODE_SELECTED: _("Adjusted by"),
                GoalActivityType.COMPLETED: _("Approved by"),
            }.get(entry.event_type, _("Added by")) if entry.actor else ""
    history_preserved_params = [
        (key, value)
        for key in request.GET
        if key
        not in HISTORY_FILTERS
        for value in request.GET.getlist(key)
    ]
    history_filter_params = [
        ("history_child", history_child_id),
        ("history_activity", history_activity),
        ("history_date", history_date if history_date != "any" else ""),
        ("history_start", history_custom_start if history_date == "custom" else ""),
        ("history_end", history_custom_end if history_date == "custom" else ""),
    ]
    history_filter_params = [(key, value) for key, value in history_filter_params if value]
    history_pagination_query = urlencode([*history_preserved_params, *history_filter_params])
    if history_pagination_query:
        history_pagination_query += "&"
    history_child = history_children_by_id.get(history_child_id)
    history_child_name = history_child.name if history_child else ""
    calendar_form = None
    if not is_caregiver and history_children:
        calendar_start = history_start or history_end or today
        calendar_form = AssignmentCalendarForm(
            history_children, prefix="calendar",
            initial={
                "child": request.GET.get("calendar-child") or history_child_id,
                "start": request.GET.get("calendar-start") or calendar_start,
                "end": request.GET.get("calendar-end") or history_end or calendar_start + timedelta(days=6),
                "include_titles": request.GET.get("calendar-include_titles") == "on",
            },
        )
    pending_requests = _pending_request_items(
        goals_by_child, child_ids=child_ids, include_achievements=not is_caregiver,
    )
    pending_revision = _pending_request_revision(pending_requests)
    parent_accounts = list(
        get_user_model()
        .objects.filter(is_active=True, caregiver_profile__isnull=True)
        .order_by("username")
    )

    tasks = list(Task.objects.filter(is_deleted=False))
    for task in tasks:
        task.mission_fields = list(TaskForm(instance=task, auto_id=f"id_task_{task.pk}_%s"))[2:]
    mission_help = available_help(
        MissionHelpRequest.objects.filter(occurrence__child_id__in=child_ids).select_related("occurrence__child"),
    )[:20]
    rewards = list(Reward.objects.filter(is_deleted=False))
    for reward in rewards:
        reward.shop_fields = [
            field for field in RewardForm(instance=reward, auto_id=f"id_reward_{reward.pk}_%s")
            if field.name not in ("title", "cost", "icon")
        ]
    context = {
            "children": children,
            "is_caregiver": is_caregiver,
            "caregiver_profile": caregiver,
            "today": today,
            "pending_requests": pending_requests,
            "pending_count": len(pending_requests),
            "pending_revision": pending_revision,
            "tasks": tasks,
            "active_tasks": Task.objects.filter(is_active=True, is_deleted=False),
            "consequence_categories": BehaviorCategory.objects.filter(is_active=True),
            "penalties": PenaltyTemplate.objects.filter(is_deleted=False),
            "active_penalties": PenaltyTemplate.objects.filter(
                is_active=True,
                is_deleted=False,
            ),
            "rewards": rewards,
            "lottery_retired": settings.LOTTERY_RETIRED,
            "goals": all_goals,
            "goal_children": children,
            "ledger_page": ledger_page,
            "history_children": history_children,
            "calendar_form": calendar_form,
            "calendar_export_open": bool(request.GET.get("calendar-child")),
            "history_child_id": history_child_id,
            "history_child_name": history_child_name,
            "history_date": history_date,
            "history_custom_start": history_custom_start,
            "history_custom_end": history_custom_end,
            "history_date_error": history_date_error,
            "history_child_error": history_child_error,
            "history_options": history_options.items(),
            "history_return_params": [(key, request.GET[key]) for key in HISTORY_FILTERS if request.GET.get(key)],
            "history_activity": history_activity,
            "history_activity_label": history_options.get(history_activity, ""),
            "history_filter_count": sum(
                bool(value)
                for value in (
                    history_child_id,
                    history_activity,
                    history_date != "any" or history_custom_start or history_custom_end,
                )
            ),
            "history_filters_active": bool(
                history_child_id
                or history_activity
                or history_date != "any"
                or history_custom_start
                or history_custom_end
            ),
            "history_preserved_params": history_preserved_params,
            "history_pagination_query": history_pagination_query,
            "history_export_query": urlencode(history_filter_params),
            "mission_help": mission_help,
            "task_form": TaskForm(auto_id="id_new_task_%s"),
            "penalty_form": PenaltyForm(auto_id="id_new_penalty_%s"),
            "reward_form": RewardForm(auto_id="id_new_reward_%s"),
            "parent_account_form": ParentAccountForm(auto_id="id_new_parent_%s"),
            "child_account_form": ChildAccountForm(auto_id="id_new_child_%s"),
            "xp_curve_form": XPCurveForm(initial={"factor": FamilySettings.load().xp_curve_factor}),
            "level_unlocks": LevelUnlock.objects.filter(earned_by_level=True) if not is_caregiver else (),
            "family_preferences_form": FamilyPreferencesForm(
                instance=FamilySettings.load(),
                auto_id="id_family_preferences_%s",
            ),
            "network_access_form": NetworkAccessForm(
                instance=FamilySettings.load(),
                current_ip=client_ip(request),
                auto_id="id_network_access_%s",
            ),
            "current_client_ip": client_ip(request),
            # Keep inactive-but-unrevoked devices visible so every parent can
            # review and revoke a token that still grants child access.
            "paired_devices": list(
                DeviceToken.objects.filter(revoked_at__isnull=True)
                .select_related("created_by")
            ),
            "has_paired_devices": DeviceToken.objects.filter(
                revoked_at__isnull=True
            ).exists(),
            "device_pairing_share": request.session.pop("device_pairing_share", None),
            "current_device": current_device(request),
            "backup_settings_form": BackupSettingsForm(),
            "smtp_status": public_smtp_config(),
            "smtp_settings_form": SmtpSettingsForm(
                initial=public_smtp_config(),
                auto_id="id_smtp_settings_%s",
            ),
            "backup_audit_events": BackupAuditEvent.objects.select_related("actor")[:5],
            "feedback_page": feedback_page,
            "feedback_status": feedback_status,
            "feedback_type": feedback_type,
            "feedback_status_choices": FeedbackStatus.choices,
            "feedback_type_choices": FeedbackType.choices,
            "parent_account_items": [
                {
                    "account": account,
                    "form": ParentEditForm(
                        account=account,
                        actor=request.user,
                        auto_id=f"id_parent_{account.pk}_%s",
                    ),
                }
                for account in parent_accounts
            ],
            "child_account_items": [
                {
                    "child": child,
                    "form": ChildEditForm(
                        child=child,
                        auto_id=f"id_child_{child.pk}_%s",
                    ),
                }
                for child in children
            ],
        }
    if not is_caregiver:
        summary_period = request.GET.get("summary-period")
        summary_weekly = summary_period == "week"
        summary_routines = summary_period == "routines"
        summary_filters = request.GET if {"summary-date", "summary-child"} & request.GET.keys() else None
        if summary_routines and summary_filters is not None and not summary_filters.get("summary-date"):
            summary_filters = summary_filters.copy()
            summary_filters["summary-date"] = today.isoformat()
        summary_form = SummaryFilterForm(history_children, today, summary_filters, prefix="summary")
        if summary_weekly:
            summary_form.fields["date"].label = _("A date in the week")
        elif summary_routines:
            summary_form.fields["date"].label = _("End of period")
        shop_settings = FamilySettings.load()
        context.update(
            caregiver_settings_context(request),
            shop_settings=RealShopSettingsForm(instance=shop_settings),
            reward_budget=reward_budget_status(shop_settings, shop_day(shop_settings, timezone.now())),
            summary_form=summary_form,
            summary_weekly=summary_weekly,
            summary_routines=summary_routines,
            deliveries_pending=outstanding_deliveries(child_ids),
        )
        if not summary_form.is_bound or summary_form.is_valid():
            filters = summary_form.cleaned_data if summary_form.is_bound else {}
            summary_day = filters.get("date", today)
            selected = filters.get("child")
            profiles = [child for child in history_children if not selected or str(child.pk) == selected]
            zone = timezone.get_current_timezone()
            context.update(summary_day=summary_day, summary_child=selected)
            if summary_weekly:
                monday = summary_day - timedelta(days=summary_day.weekday())
                sunday = monday + timedelta(days=6)
                previous_week = monday - timedelta(days=7)
                next_week = monday + timedelta(days=7)
                context.update(
                    summary_monday=monday,
                    summary_sunday=sunday,
                    summary_previous_week=previous_week if previous_week.year > 1 else None,
                    summary_next_week=next_week if next_week <= today else None,
                    summary_rows=weekly_activity(profiles, monday, min(sunday, today), zone),
                )
            elif summary_routines:
                first_day = summary_day - timedelta(days=ROUTINE_PERIOD_DAYS - 1)
                context.update(
                    summary_routine_start=first_day,
                    summary_rows=routine_activity(profiles, first_day, summary_day, zone),
                )
            else:
                context["summary_rows"] = daily_activity(profiles, summary_day, zone)
    return render(
        request,
        "economy/parent_dashboard.html",
        context,
    )
