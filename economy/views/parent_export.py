import csv
from itertools import dropwhile
from unicodedata import category, normalize

from django.http import Http404, HttpResponseBadRequest, StreamingHttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from economy.auth import accessible_children_qs, parent_account_required
from economy.models import GoalActivityType, LedgerKind, RequestStatus
from economy.parent_history import activity_filters, history_date_range, history_export_rows


def _safe_spreadsheet_text(value):
    # Spreadsheet readers can ignore leading whitespace and control characters.
    significant = dropwhile(
        lambda char: char.isspace() or category(char) in ("Cc", "Cf"),
        normalize("NFKC", value),
    )
    if value.startswith(("\t", "\r", "\n")) or next(significant, "") in ("=", "+", "-", "@"):
        return "'" + value
    return value


class _CsvEcho:
    def write(self, value):
        return value


def _category_labels():
    return {
        "ledger": {key: str(label) for key, label in LedgerKind.choices},
        "goal_event": {key: str(label) for key, label in GoalActivityType.choices},
        "proposal_decision": {
            RequestStatus.APPROVED: _("Proposal approved"),
            RequestStatus.REJECTED: _("Proposal rejected"),
        },
        "xp": {"": _("XP earned")},
        "episode": {"": _("Episode recorded")},
        "warning": {"": _("Warning")},
        "repair_proposed": {"": _("Repair proposed")},
        "repair_completed": {"": _("Repair completed")},
        "task_decision": {"": _("Task rejected")},
        "reward_decision": {"": _("Reward rejected")},
    }


def _csv_content(rows, headings, labels, fallback_label):
    writer = csv.writer(_CsvEcho())
    yield "\ufeff" + writer.writerow(headings)
    for _, _, day, kind, child_name, code, xp, coins in rows:
        label = labels[kind].get(code, fallback_label)
        yield writer.writerow((day.isoformat(), _safe_spreadsheet_text(child_name), label, xp, coins))


@never_cache
@parent_account_required
@require_GET
def parent_history_export(request):
    child_ids = list(accessible_children_qs(request).values_list("pk", flat=True))
    selected = request.GET.get("history_child", "").strip()
    if selected:
        allowed = {str(pk): pk for pk in child_ids}
        if selected not in allowed:
            raise Http404
        child_ids = [allowed[selected]]

    activity = request.GET.get("history_activity", "").strip()
    if activity and activity not in activity_filters():
        return HttpResponseBadRequest(_("Choose a valid activity type."))

    zone = timezone.get_current_timezone()
    today = timezone.localdate(timezone=zone)
    preset = request.GET.get("history_date", "any").strip()
    if preset not in ("", "any", "week", "month", "custom"):
        return HttpResponseBadRequest(_("Enter a valid date range."))
    _preset, _start_input, _end_input, start, end, error = history_date_range(request.GET, today)
    if error:
        return HttpResponseBadRequest(error)

    rows = history_export_rows(child_ids, activity, start, end, zone)
    headings = (_("Date"), _("Child"), _("Category"), _("XP"), _("Coins"))
    response = StreamingHttpResponse(
        _csv_content(rows, headings, _category_labels(), _("Activity")),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="historico-kinkudos.csv"'
    return response
