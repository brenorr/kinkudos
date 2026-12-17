from functools import wraps
from urllib.parse import urlencode, urlsplit

from django.http import HttpResponsePermanentRedirect
from django.urls import path, reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .views import (
    ParentLoginView,
    ParentPasswordResetCompleteView,
    ParentPasswordResetConfirmView,
    ParentPasswordResetDoneView,
    ParentPasswordResetView,
    caregiver_create_pin,
    caregiver_invite_redeem,
    caregiver_login,
    changelog,
    child_acknowledge_task_response,
    child_add_goal_points,
    child_avatar,
    child_cancel_reward,
    child_change_pin,
    child_complete_assigned_task,
    child_create_proposal,
    child_dashboard,
    child_give_points,
    child_mission,
    child_mission_action,
    child_purchase_cosmetic,
    child_purchase_lottery_ticket,
    child_push_status,
    child_push_subscribe,
    child_push_unsubscribe,
    child_request_goal_completion,
    child_request_reward,
    child_resubmit_task,
    child_reveal_lottery_ticket,
    child_select,
    child_set_avatar,
    child_set_birth_date,
    child_set_character_class,
    child_set_goal_mode,
    child_set_experience,
    child_set_notifications,
    child_set_theme,
    child_start_mission,
    child_state,
    child_submit_task,
    child_theme_onboarding,
    feedback_screenshot,
    health,
    home,
    manifest,
    pair_device_via_link,
    parent_add_goal_points,
    parent_adjust_balance,
    parent_apply_assignment_preset,
    parent_apply_penalty,
    parent_assign_child_penalty,
    parent_assign_penalty,
    parent_assign_tasks,
    parent_award_task,
    parent_backup_status,
    parent_cancel_assigned_task,
    parent_cancel_assigned_task_batch,
    parent_cancel_caregiver_invite,
    parent_child_consequences,
    parent_close_goal,
    parent_configure_backup,
    parent_configure_smtp,
    parent_create_caregiver_invite,
    parent_create_catalog,
    parent_create_child_account,
    parent_create_parent_account,
    parent_dashboard,
    parent_decide_birth_date,
    parent_decide_goal_completion,
    parent_decide_proposal,
    parent_decide_reward,
    parent_decide_task,
    parent_delete_assignment_preset,
    parent_delete_catalog,
    parent_delete_goal,
    parent_edit_catalog,
    parent_edit_child_account,
    parent_edit_goal,
    parent_edit_parent_account,
    parent_generate_pairing_link,
    parent_pair_device,
    parent_pending_state,
    parent_remove_caregiver,
    parent_remove_child_account,
    parent_remove_parent_account,
    parent_rename_device,
    parent_repeat_mission,
    parent_return_goal_points,
    parent_reverse_ledger_entry,
    parent_revoke_all_devices,
    parent_revoke_device,
    parent_reward_delivery,
    parent_reward_shops,
    parent_run_backup,
    parent_save_assignment_preset,
    parent_set_min_balance,
    parent_set_unlock_active,
    parent_toggle_assignment_preset,
    parent_toggle_catalog,
    parent_unlock_caregiver,
    parent_unlock_child,
    parent_update_family_preferences,
    parent_update_feedback_status,
    parent_update_network_access,
    parent_update_xp_curve,
    push_status,
    push_subscribe,
    push_unsubscribe,
    service_worker,
    session_logout,
    setup,
    submit_feedback,
    task_evidence,
)
from .views import achievements as achievement_views
from .views import campaigns as campaign_views
from .views import guardians as guardian_views
from .views import pets as pet_views
from .views.character import child_change_equipment, child_character, child_preview_cosmetic
from .views.integrations import (
    parent_integration_tokens,
    parent_revoke_integration_token,
    pending_requests_api,
)
from .views.parent_export import parent_calendar_export, parent_history_export


def _legacy_query_string(request, url_name):
    """Keep only known, safe query parameters during a legacy redirect."""

    if url_name == "changelog":
        page = request.GET.get("page", "")
        if page and page.isascii() and page.isdigit():
            return urlencode({"page": page})
        return ""

    if url_name != "parent_login":
        return ""

    next_values = request.GET.getlist("next")
    if len(next_values) != 1:
        return ""
    next_url = next_values[0]
    if (
        not next_url.startswith("/")
        or next_url.startswith("//")
        or "\\" in next_url
    ):
        return ""
    parsed = urlsplit(next_url)
    if (
        parsed.scheme
        or parsed.netloc
        or not url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        )
    ):
        return ""
    return urlencode({"next": next_url})


def _legacy_route(view, url_name):
    """Redirect legacy GETs while preserving mutating request semantics."""

    @wraps(view)
    def route(request, *args, **kwargs):
        if request.method in {"GET", "HEAD"}:
            destination = reverse(url_name, args=args, kwargs=kwargs)
            query_string = _legacy_query_string(request, url_name)
            if query_string:
                destination = f"{destination}?{query_string}"
            return HttpResponsePermanentRedirect(destination)
        return view(request, *args, **kwargs)

    return route

urlpatterns = [
    path("", home, name="home"),
    path("setup/", setup, name="setup"),
    path("changes/", changelog, name="changelog"),
    path("health/", health, name="health"),
    path("manifest.webmanifest", manifest, name="manifest"),
    path("service-worker.js", service_worker, name="service_worker"),
    path("feedback/", submit_feedback, name="submit_feedback"),
    path(
        "feedback/<int:report_id>/screenshot/",
        feedback_screenshot,
        name="feedback_screenshot",
    ),
    path("login/", ParentLoginView.as_view(), name="parent_login"),
    path(
        "password/reset/",
        ParentPasswordResetView.as_view(),
        name="password_reset",
    ),
    path(
        "password/reset/sent/",
        ParentPasswordResetDoneView.as_view(),
        name="password_reset_done",
    ),
    path(
        "password/new/<uidb64>/<token>/",
        ParentPasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "password/changed/",
        ParentPasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
    path("logout/", session_logout, name="logout"),
    path(
        "pair-device/",
        pair_device_via_link,
        name="pair_device_via_link",
    ),
    path(
        "guest-invite/",
        caregiver_invite_redeem,
        name="caregiver_invite_redeem",
    ),
    path(
        "guest-invite/pin/",
        caregiver_create_pin,
        name="caregiver_create_pin",
    ),
    path(
        "guest/<str:login_code>/",
        caregiver_login,
        name="caregiver_login",
    ),
    path("child/", child_select, name="child_select"),
    path("child/home/", child_dashboard, name="child_dashboard"),
    path("child/adventures/", campaign_views.child_adventures, name="child_adventures"),
    path("child/achievements/", achievement_views.child_achievements, name="child_achievements"),
    path("child/pet/", pet_views.child_pet, name="child_pet"),
    path("child/adventures/run/<int:run_id>/chapter/<int:chapter_id>/pet/", pet_views.child_chapter_pet,
         name="child_chapter_pet"),
    path("child/adventures/state/", campaign_views.child_adventure_state, name="child_adventure_state"),
    path("child/adventures/run/<int:run_id>/", campaign_views.child_campaign_run_action, name="child_campaign_run_action"),
    path("child/guardians/", guardian_views.child_guardian_wall, name="child_guardian_wall"),
    path("child/guardians/avatar/<int:profile_id>/", guardian_views.child_guardian_avatar, name="child_guardian_avatar"),
    path("child/story/<int:session_id>/", guardian_views.child_story, name="child_story"),
    path("child/state/", child_state, name="child_state"),
    path(
        "child/first-login/",
        child_theme_onboarding,
        name="child_theme_onboarding",
    ),
    path("child/avatar/<int:child_id>/", child_avatar, name="child_avatar"),
    path("child/tasks/<int:task_id>/start/", child_start_mission, name="child_start_mission"),
    path("child/missions/<int:occurrence_id>/", child_mission, name="child_mission"),
    path("child/missions/<int:occurrence_id>/act/", child_mission_action, name="child_mission_action"),
    path("child/tasks/<int:task_id>/submit/", child_submit_task, name="child_submit_task"),
    path(
        "child/assigned-tasks/<int:assigned_task_id>/complete/",
        child_complete_assigned_task,
        name="child_complete_assigned_task",
    ),
    path(
        "child/task-requests/<int:claim_id>/resubmit/",
        child_resubmit_task,
        name="child_resubmit_task",
    ),
    path(
        "child/task-requests/<int:claim_id>/acknowledge/",
        child_acknowledge_task_response,
        name="child_acknowledge_task_response",
    ),
    path(
        "child/task-evidence/<int:claim_id>/<str:size>/",
        task_evidence,
        name="task_evidence",
    ),
    path(
        "child/rewards/<int:reward_id>/request/",
        child_request_reward,
        name="child_request_reward",
    ),
    path("child/cosmetics/<int:offer_id>/purchase/", child_purchase_cosmetic, name="child_purchase_cosmetic"),
    path(
        "child/lottery/purchase/",
        child_purchase_lottery_ticket,
        name="child_purchase_lottery_ticket",
    ),
    path(
        "child/lottery/<int:ticket_id>/reveal/",
        child_reveal_lottery_ticket,
        name="child_reveal_lottery_ticket",
    ),
    path(
        "child/reward-requests/<int:request_id>/cancel/",
        child_cancel_reward,
        name="child_cancel_reward",
    ),
    path("child/proposals/create/", child_create_proposal, name="child_create_proposal"),
    path(
        "child/goals/<int:goal_id>/mode/",
        child_set_goal_mode,
        name="child_set_goal_mode",
    ),
    path(
        "child/goals/<int:goal_id>/add-points/",
        child_add_goal_points,
        name="child_add_goal_points",
    ),
    path(
        "child/goals/<int:goal_id>/request-completion/",
        child_request_goal_completion,
        name="child_request_goal_completion",
    ),
    path("child/character-class/", child_set_character_class, name="child_set_character_class"),
    path("child/character/", child_character, name="child_character"),
    path("child/character/try/<int:grant_id>/", child_preview_cosmetic, name="child_preview_cosmetic"),
    path("child/character/equip/<int:grant_id>/", child_change_equipment, {"equip": True}, name="child_equip_cosmetic"),
    path("child/character/unequip/<int:grant_id>/", child_change_equipment, {"equip": False}, name="child_unequip_cosmetic"),
    path("child/theme/", child_set_theme, name="child_set_theme"),
    path("child/preferences/", child_set_experience, name="child_set_experience"),
    path("child/notifications/", child_set_notifications, name="child_set_notifications"),
    path("child/gifts/points/", child_give_points, name="child_give_points"),
    path("child/birthday/", child_set_birth_date, name="child_set_birth_date"),
    path("child/pin/", child_change_pin, name="child_change_pin"),
    path("child/avatar/", child_set_avatar, name="child_set_avatar"),
    path("parents/", parent_dashboard, name="parent_dashboard"),
    path("api/v1/pending-requests/", pending_requests_api, name="pending_requests_api"),
    path("parents/settings/integrations/", parent_integration_tokens, name="parent_integration_tokens"),
    path(
        "parents/settings/integrations/<int:token_id>/revoke/",
        parent_revoke_integration_token,
        name="parent_revoke_integration_token",
    ),
    path("parents/history/export/", parent_history_export, name="parent_history_export"),
    path("parents/calendar/export/", parent_calendar_export, name="parent_calendar_export"),
    path("parents/adventures/", campaign_views.parent_campaigns, name="parent_campaigns"),
    path("parents/adventures/create/", campaign_views.parent_campaign_editor, name="parent_campaign_create"),
    path("parents/adventures/edit/<int:campaign_id>/", campaign_views.parent_campaign_editor, name="parent_campaign_edit"),
    path("parents/adventures/child/<int:child_id>/", campaign_views.parent_campaign_child, name="parent_campaign_child"),
    path("parents/adventures/child/<int:child_id>/run/<int:run_id>/", campaign_views.parent_campaign_run_action,
         name="parent_campaign_run_action"),
    path("parents/adventures/child/<int:child_id>/run/<int:run_id>/step/<int:requirement_id>/",
         campaign_views.parent_campaign_link, name="parent_campaign_link"),
    path("parents/achievements/", achievement_views.parent_achievements, name="parent_achievements"),
    path("parents/achievements/claim/<int:claim_id>/", achievement_views.parent_achievement_decision,
         name="parent_achievement_decision"),
    path("parents/guardians/", guardian_views.parent_guardians, name="parent_guardians"),
    path("parents/guardians/profile/", guardian_views.parent_guardian_profile, name="parent_guardian_profile"),
    path("parents/guardians/child/<int:child_id>/", guardian_views.parent_guardian_child, name="parent_guardian_child"),
    path("parents/guardians/child/<int:child_id>/help/<int:help_id>/", guardian_views.parent_answer_mission_help,
         name="parent_answer_mission_help"),
    path("parents/guardians/child/<int:child_id>/cooperative/<int:occurrence_id>/",
         guardian_views.parent_record_cooperative_participants, name="parent_record_cooperative_participants"),
    path("parents/guardians/story/<int:session_id>/", guardian_views.parent_story, name="parent_story"),
    path("parents/guardians/story/<int:session_id>/state/", guardian_views.parent_story_state, name="parent_story_state"),
    path(
        "parents/pending-requests/state/",
        parent_pending_state,
        name="parent_pending_state",
    ),
    path(
        "parents/goals/<int:goal_id>/add-points/",
        parent_add_goal_points,
        name="parent_add_goal_points",
    ),
    path(
        "parents/goals/<int:goal_id>/return-points/",
        parent_return_goal_points,
        name="parent_return_goal_points",
    ),
    path(
        "parents/goals/<int:goal_id>/edit/",
        parent_edit_goal,
        name="parent_edit_goal",
    ),
    path(
        "parents/goals/<int:goal_id>/close/",
        parent_close_goal,
        name="parent_close_goal",
    ),
    path(
        "parents/goals/<int:goal_id>/delete/",
        parent_delete_goal,
        name="parent_delete_goal",
    ),
    path(
        "parents/goal-requests/<int:request_id>/<str:decision>/",
        parent_decide_goal_completion,
        name="parent_decide_goal_completion",
    ),
    path(
        "parents/accounts/parents/new/",
        parent_create_parent_account,
        name="parent_create_parent_account",
    ),
    path(
        "parents/accounts/children/new/",
        parent_create_child_account,
        name="parent_create_child_account",
    ),
    path(
        "parents/accounts/parents/<int:account_id>/edit/",
        parent_edit_parent_account,
        name="parent_edit_parent_account",
    ),
    path(
        "parents/accounts/parents/<int:account_id>/remove/",
        parent_remove_parent_account,
        name="parent_remove_parent_account",
    ),
    path(
        "parents/accounts/children/<int:child_id>/edit/",
        parent_edit_child_account,
        name="parent_edit_child_account",
    ),
    path(
        "parents/accounts/children/<int:child_id>/remove/",
        parent_remove_child_account,
        name="parent_remove_child_account",
    ),
    path(
        "parents/catalog/<str:kind>/",
        parent_create_catalog,
        name="parent_create_catalog",
    ),
    path(
        "parents/catalog/<str:kind>/<int:item_id>/toggle/",
        parent_toggle_catalog,
        name="parent_toggle_catalog",
    ),
    path(
        "parents/catalog/<str:kind>/<int:item_id>/edit/",
        parent_edit_catalog,
        name="parent_edit_catalog",
    ),
    path(
        "parents/catalog/<str:kind>/<int:item_id>/delete/",
        parent_delete_catalog,
        name="parent_delete_catalog",
    ),
    path(
        "parents/tasks/<int:claim_id>/<str:decision>/",
        parent_decide_task,
        name="parent_decide_task",
    ),
    path(
        "parents/rewards/<int:request_id>/<str:decision>/",
        parent_decide_reward,
        name="parent_decide_reward",
    ),
    path(
        "parents/proposals/<int:proposal_id>/<str:decision>/",
        parent_decide_proposal,
        name="parent_decide_proposal",
    ),
    path(
        "parents/birthday-requests/<int:request_id>/<str:decision>/",
        parent_decide_birth_date,
        name="parent_decide_birth_date",
    ),
    path(
        "parents/children/<int:child_id>/balance/",
        parent_adjust_balance,
        name="parent_adjust_balance",
    ),
    path(
        "parents/ledger/<int:entry_id>/reverse/",
        parent_reverse_ledger_entry,
        name="parent_reverse_ledger_entry",
    ),
    path(
        "parents/children/<int:child_id>/penalty/",
        parent_apply_penalty,
        name="parent_apply_penalty",
    ),
    path(
        "parents/children/<int:child_id>/consequences/",
        parent_child_consequences,
        name="parent_child_consequences",
    ),
    path(
        "parents/children/<int:child_id>/award-task/",
        parent_award_task,
        name="parent_award_task",
    ),
    path("parents/children/<int:child_id>/missions/repeat/", parent_repeat_mission, name="parent_repeat_mission"),
    path(
        "parents/children/<int:child_id>/assign-tasks/",
        parent_assign_tasks,
        name="parent_assign_tasks",
    ),
    path(
        "parents/children/<int:child_id>/assignment-presets/save/",
        parent_save_assignment_preset,
        name="parent_save_assignment_preset",
    ),
    path(
        "parents/assignment-presets/<int:preset_id>/apply/",
        parent_apply_assignment_preset,
        name="parent_apply_assignment_preset",
    ),
    path(
        "parents/assignment-presets/<int:preset_id>/toggle/",
        parent_toggle_assignment_preset,
        name="parent_toggle_assignment_preset",
    ),
    path(
        "parents/assignment-presets/<int:preset_id>/delete/",
        parent_delete_assignment_preset,
        name="parent_delete_assignment_preset",
    ),
    path(
        "parents/assigned-tasks/<int:assigned_task_id>/cancel/",
        parent_cancel_assigned_task,
        name="parent_cancel_assigned_task",
    ),
    path(
        "parents/assigned-task-batches/<int:batch_id>/cancel/",
        parent_cancel_assigned_task_batch,
        name="parent_cancel_assigned_task_batch",
    ),
    path(
        "parents/children/<int:child_id>/assign-penalty/",
        parent_assign_child_penalty,
        name="parent_assign_child_penalty",
    ),
    path(
        "parents/penalties/<int:penalty_id>/assign/",
        parent_assign_penalty,
        name="parent_assign_penalty",
    ),
    path(
        "parents/children/<int:child_id>/minimum-balance/",
        parent_set_min_balance,
        name="parent_set_min_balance",
    ),
    path(
        "parents/children/<int:child_id>/unlock/",
        parent_unlock_child,
        name="parent_unlock_child",
    ),
    path(
        "parents/guests/invite/",
        parent_create_caregiver_invite,
        name="parent_create_caregiver_invite",
    ),
    path(
        "parents/guests/invites/<int:invite_id>/cancel/",
        parent_cancel_caregiver_invite,
        name="parent_cancel_caregiver_invite",
    ),
    path(
        "parents/guests/<int:caregiver_id>/remove/",
        parent_remove_caregiver,
        name="parent_remove_caregiver",
    ),
    path(
        "parents/guests/<int:caregiver_id>/unlock/",
        parent_unlock_caregiver,
        name="parent_unlock_caregiver",
    ),
    path(
        "parents/settings/family/",
        parent_update_family_preferences,
        name="parent_update_family_preferences",
    ),
    path("parents/reward-shops/", parent_reward_shops, name="parent_reward_shops"),
    path("parents/reward-shops/orders/<int:order_id>/<str:action>/", parent_reward_delivery, name="parent_reward_delivery"),
    path("parents/settings/xp-curve/", parent_update_xp_curve, name="parent_update_xp_curve"),
    path(
        "parents/settings/unlocks/<int:unlock_id>/active/",
        parent_set_unlock_active,
        name="parent_set_unlock_active",
    ),
    path(
        "parents/settings/network/",
        parent_update_network_access,
        name="parent_update_network_access",
    ),
    path(
        "parents/devices/pair/",
        parent_pair_device,
        name="parent_pair_device",
    ),
    path(
        "parents/devices/pairing-link/",
        parent_generate_pairing_link,
        name="parent_generate_pairing_link",
    ),
    path(
        "parents/devices/<int:device_id>/revoke/",
        parent_revoke_device,
        name="parent_revoke_device",
    ),
    path(
        "parents/devices/<int:device_id>/rename/",
        parent_rename_device,
        name="parent_rename_device",
    ),
    path(
        "parents/devices/revoke-all/",
        parent_revoke_all_devices,
        name="parent_revoke_all_devices",
    ),
    path(
        "parents/settings/backup/",
        parent_configure_backup,
        name="parent_configure_backup",
    ),
    path(
        "parents/settings/backup/status/",
        parent_backup_status,
        name="parent_backup_status",
    ),
    path(
        "parents/settings/email/",
        parent_configure_smtp,
        name="parent_configure_smtp",
    ),
    path(
        "parents/settings/backup/run/",
        parent_run_backup,
        name="parent_run_backup",
    ),
    path(
        "parents/feedback/<int:report_id>/status/",
        parent_update_feedback_status,
        name="parent_update_feedback_status",
    ),
    path("push/subscribe/", push_subscribe, name="push_subscribe"),
    path("push/status/", push_status, name="push_status"),
    path("push/unsubscribe/", push_unsubscribe, name="push_unsubscribe"),
    path("child/push/subscribe/", child_push_subscribe, name="child_push_subscribe"),
    path("child/push/status/", child_push_status, name="child_push_status"),
    path("child/push/unsubscribe/", child_push_unsubscribe, name="child_push_unsubscribe"),
]


# Legacy aliases intentionally have no URL names, so reverse() only emits the
# English canonical routes above. GET and HEAD requests receive a permanent
# redirect; other methods are handled by the original view without changing
# their method or request body.
urlpatterns += [
    path("pakeitimai/", _legacy_route(changelog, "changelog")),
    path("atsiliepimas/", _legacy_route(submit_feedback, "submit_feedback")),
    path(
        "atsiliepimas/<int:report_id>/nuotrauka/",
        _legacy_route(feedback_screenshot, "feedback_screenshot"),
    ),
    path("prisijungti/", _legacy_route(ParentLoginView.as_view(), "parent_login")),
    path(
        "slaptazodis/atkurti/",
        _legacy_route(ParentPasswordResetView.as_view(), "password_reset"),
    ),
    path(
        "slaptazodis/issiusta/",
        _legacy_route(ParentPasswordResetDoneView.as_view(), "password_reset_done"),
    ),
    path(
        "slaptazodis/naujas/<uidb64>/<token>/",
        _legacy_route(ParentPasswordResetConfirmView.as_view(), "password_reset_confirm"),
    ),
    path(
        "slaptazodis/pakeistas/",
        _legacy_route(ParentPasswordResetCompleteView.as_view(), "password_reset_complete"),
    ),
    path("atsijungti/", _legacy_route(session_logout, "logout")),
    path("susieti-irengini/", _legacy_route(pair_device_via_link, "pair_device_via_link")),
    path("vaikas/", _legacy_route(child_select, "child_select")),
    path("vaikas/mano/", _legacy_route(child_dashboard, "child_dashboard")),
    path("vaikas/busena/", _legacy_route(child_state, "child_state")),
    path(
        "vaikas/pirmas-prisijungimas/",
        _legacy_route(child_theme_onboarding, "child_theme_onboarding"),
    ),
    path("vaikas/avataras/<int:child_id>/", _legacy_route(child_avatar, "child_avatar")),
    path("vaikas/darbas/<int:task_id>/", _legacy_route(child_submit_task, "child_submit_task")),
    path(
        "vaikas/paskirtas-darbas/<int:assigned_task_id>/atlikta/",
        _legacy_route(child_complete_assigned_task, "child_complete_assigned_task"),
    ),
    path(
        "vaikas/darbo-prasymas/<int:claim_id>/pateikti-is-naujo/",
        _legacy_route(child_resubmit_task, "child_resubmit_task"),
    ),
    path(
        "vaikas/darbo-prasymas/<int:claim_id>/supratau/",
        _legacy_route(child_acknowledge_task_response, "child_acknowledge_task_response"),
    ),
    path(
        "darbo-irodymas/<int:claim_id>/<str:size>/",
        _legacy_route(task_evidence, "task_evidence"),
    ),
    path(
        "vaikas/prizas/<int:reward_id>/",
        _legacy_route(child_request_reward, "child_request_reward"),
    ),
    path(
        "vaikas/loterija/pirkti/",
        _legacy_route(child_purchase_lottery_ticket, "child_purchase_lottery_ticket"),
    ),
    path(
        "vaikas/loterija/<int:ticket_id>/atidengti/",
        _legacy_route(child_reveal_lottery_ticket, "child_reveal_lottery_ticket"),
    ),
    path(
        "vaikas/prizo-prasymas/<int:request_id>/atsaukti/",
        _legacy_route(child_cancel_reward, "child_cancel_reward"),
    ),
    path("vaikas/pasiulyti/", _legacy_route(child_create_proposal, "child_create_proposal")),
    path(
        "vaikas/tikslas/<int:goal_id>/rezimas/",
        _legacy_route(child_set_goal_mode, "child_set_goal_mode"),
    ),
    path(
        "vaikas/tikslas/<int:goal_id>/prideti/",
        _legacy_route(child_add_goal_points, "child_add_goal_points"),
    ),
    path(
        "vaikas/tikslas/<int:goal_id>/uzbaigti/",
        _legacy_route(child_request_goal_completion, "child_request_goal_completion"),
    ),
    path("vaikas/tema/", _legacy_route(child_set_theme, "child_set_theme")),
    path("vaikas/dovana/", _legacy_route(child_give_points, "child_give_points")),
    path("vaikas/gimtadienis/", _legacy_route(child_set_birth_date, "child_set_birth_date")),
    path("vaikas/pin/", _legacy_route(child_change_pin, "child_change_pin")),
    path("vaikas/avataras/", _legacy_route(child_set_avatar, "child_set_avatar")),
    path("tevai/", _legacy_route(parent_dashboard, "parent_dashboard")),
    path(
        "tevai/laukianciu-prasymu-busena/",
        _legacy_route(parent_pending_state, "parent_pending_state"),
    ),
    path(
        "tevai/tikslai/<int:goal_id>/prideti/",
        _legacy_route(parent_add_goal_points, "parent_add_goal_points"),
    ),
    path(
        "tevai/tikslai/<int:goal_id>/grazinti/",
        _legacy_route(parent_return_goal_points, "parent_return_goal_points"),
    ),
    path(
        "tevai/tikslai/<int:goal_id>/redaguoti/",
        _legacy_route(parent_edit_goal, "parent_edit_goal"),
    ),
    path(
        "tevai/tikslai/<int:goal_id>/uzdaryti/",
        _legacy_route(parent_close_goal, "parent_close_goal"),
    ),
    path(
        "tevai/tikslai/<int:goal_id>/istrinti/",
        _legacy_route(parent_delete_goal, "parent_delete_goal"),
    ),
    path(
        "tevai/tikslo-prasymas/<int:request_id>/<str:decision>/",
        _legacy_route(parent_decide_goal_completion, "parent_decide_goal_completion"),
    ),
    path(
        "tevai/paskyros/tevai/nauja/",
        _legacy_route(parent_create_parent_account, "parent_create_parent_account"),
    ),
    path(
        "tevai/paskyros/vaikai/nauja/",
        _legacy_route(parent_create_child_account, "parent_create_child_account"),
    ),
    path(
        "tevai/paskyros/tevai/<int:account_id>/redaguoti/",
        _legacy_route(parent_edit_parent_account, "parent_edit_parent_account"),
    ),
    path(
        "tevai/paskyros/tevai/<int:account_id>/salinti/",
        _legacy_route(parent_remove_parent_account, "parent_remove_parent_account"),
    ),
    path(
        "tevai/paskyros/vaikai/<int:child_id>/redaguoti/",
        _legacy_route(parent_edit_child_account, "parent_edit_child_account"),
    ),
    path(
        "tevai/paskyros/vaikai/<int:child_id>/salinti/",
        _legacy_route(parent_remove_child_account, "parent_remove_child_account"),
    ),
    path(
        "tevai/katalogas/<str:kind>/",
        _legacy_route(parent_create_catalog, "parent_create_catalog"),
    ),
    path(
        "tevai/katalogas/<str:kind>/<int:item_id>/perjungti/",
        _legacy_route(parent_toggle_catalog, "parent_toggle_catalog"),
    ),
    path(
        "tevai/katalogas/<str:kind>/<int:item_id>/redaguoti/",
        _legacy_route(parent_edit_catalog, "parent_edit_catalog"),
    ),
    path(
        "tevai/katalogas/<str:kind>/<int:item_id>/trinti/",
        _legacy_route(parent_delete_catalog, "parent_delete_catalog"),
    ),
    path(
        "tevai/darbas/<int:claim_id>/<str:decision>/",
        _legacy_route(parent_decide_task, "parent_decide_task"),
    ),
    path(
        "tevai/prizas/<int:request_id>/<str:decision>/",
        _legacy_route(parent_decide_reward, "parent_decide_reward"),
    ),
    path(
        "tevai/pasiulymas/<int:proposal_id>/<str:decision>/",
        _legacy_route(parent_decide_proposal, "parent_decide_proposal"),
    ),
    path(
        "tevai/gimtadienis/<int:request_id>/<str:decision>/",
        _legacy_route(parent_decide_birth_date, "parent_decide_birth_date"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/balansas/",
        _legacy_route(parent_adjust_balance, "parent_adjust_balance"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/bausme/",
        _legacy_route(parent_apply_penalty, "parent_apply_penalty"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/atliktas-darbas/",
        _legacy_route(parent_award_task, "parent_award_task"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/paskirti-darbus/",
        _legacy_route(parent_assign_tasks, "parent_assign_tasks"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/issaugoti-darbu-rinkini/",
        _legacy_route(parent_save_assignment_preset, "parent_save_assignment_preset"),
    ),
    path(
        "tevai/darbu-rinkinys/<int:preset_id>/pritaikyti/",
        _legacy_route(parent_apply_assignment_preset, "parent_apply_assignment_preset"),
    ),
    path(
        "tevai/darbu-rinkinys/<int:preset_id>/pauze/",
        _legacy_route(parent_toggle_assignment_preset, "parent_toggle_assignment_preset"),
    ),
    path(
        "tevai/darbu-rinkinys/<int:preset_id>/istrinti/",
        _legacy_route(parent_delete_assignment_preset, "parent_delete_assignment_preset"),
    ),
    path(
        "tevai/paskirtas-darbas/<int:assigned_task_id>/atsaukti/",
        _legacy_route(parent_cancel_assigned_task, "parent_cancel_assigned_task"),
    ),
    path(
        "tevai/paskirtu-darbu-sarasas/<int:batch_id>/atsaukti/",
        _legacy_route(parent_cancel_assigned_task_batch, "parent_cancel_assigned_task_batch"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/skirti-nuoboda/",
        _legacy_route(parent_assign_child_penalty, "parent_assign_child_penalty"),
    ),
    path(
        "tevai/nuoboda/<int:penalty_id>/skirti/",
        _legacy_route(parent_assign_penalty, "parent_assign_penalty"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/limitas/",
        _legacy_route(parent_set_min_balance, "parent_set_min_balance"),
    ),
    path(
        "tevai/vaikas/<int:child_id>/atrakinti/",
        _legacy_route(parent_unlock_child, "parent_unlock_child"),
    ),
    path(
        "tevai/nustatymai/seima/",
        _legacy_route(parent_update_family_preferences, "parent_update_family_preferences"),
    ),
    path(
        "tevai/nustatymai/tinklas/",
        _legacy_route(parent_update_network_access, "parent_update_network_access"),
    ),
    path(
        "tevai/irenginiai/susieti-si/",
        _legacy_route(parent_pair_device, "parent_pair_device"),
    ),
    path(
        "tevai/irenginiai/nuoroda/",
        _legacy_route(parent_generate_pairing_link, "parent_generate_pairing_link"),
    ),
    path(
        "tevai/irenginiai/<int:device_id>/atsaukti/",
        _legacy_route(parent_revoke_device, "parent_revoke_device"),
    ),
    path(
        "tevai/irenginiai/<int:device_id>/pervadinti/",
        _legacy_route(parent_rename_device, "parent_rename_device"),
    ),
    path(
        "tevai/irenginiai/atsaukti-visus/",
        _legacy_route(parent_revoke_all_devices, "parent_revoke_all_devices"),
    ),
    path(
        "tevai/nustatymai/kopijos/",
        _legacy_route(parent_configure_backup, "parent_configure_backup"),
    ),
    path(
        "tevai/nustatymai/el-pastas/",
        _legacy_route(parent_configure_smtp, "parent_configure_smtp"),
    ),
    path(
        "tevai/nustatymai/kopijos/paleisti/",
        _legacy_route(parent_run_backup, "parent_run_backup"),
    ),
    path(
        "tevai/atsiliepimas/<int:report_id>/busena/",
        _legacy_route(parent_update_feedback_status, "parent_update_feedback_status"),
    ),
    path(
        "vaikas/push/subscribe/",
        _legacy_route(child_push_subscribe, "child_push_subscribe"),
    ),
    path(
        "vaikas/push/unsubscribe/",
        _legacy_route(child_push_unsubscribe, "child_push_unsubscribe"),
    ),
]
