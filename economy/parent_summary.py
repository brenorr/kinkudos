from datetime import datetime, time, timedelta

from django import forms
from django.db.models import Count, F, OuterRef, Subquery, Window
from django.db.models.functions import RowNumber, TruncDate
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from economy.forms import ConstrainedDateInput, StyledFormMixin
from economy.missions import credited_occurrences
from economy.models import (
    AchievementAward,
    CampaignRun,
    CampaignRunStatus,
    ChapterCompletion,
    MissionHelpRequest,
    MissionOccurrence,
    RequestStatus,
    RewardRequest,
)

DETAIL_LIMIT = 5


class SummaryFilterForm(StyledFormMixin, forms.Form):
    date = forms.DateField(
        label=_("Date"), required=False,
        widget=ConstrainedDateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    child = forms.ChoiceField(label=_("Child"), required=False, error_messages={
        "invalid_choice": _("Choose a child available in this account."),
    })

    def __init__(self, children, today, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = today
        self.initial["date"] = today
        self.fields["date"].widget.attrs["max"] = today.isoformat()
        self.fields["child"].choices = [("", _("All children")), *((str(child.pk), child.name) for child in children)]

    def clean_date(self):
        day = self.cleaned_data["date"] or self.today
        if day > self.today:
            raise forms.ValidationError(_("Choose today or an earlier date."))
        # The first year cannot be converted safely at the edges in all time zones.
        if day.year == 1:
            raise forms.ValidationError(_("Enter a valid date."))
        return day


def outstanding_deliveries(child_ids):
    return RewardRequest.objects.filter(
        child_id__in=child_ids, status=RequestStatus.APPROVED,
        fulfilled_at__isnull=True, refunded_at__isnull=True,
    ).count()


def _grouped_activity(query, child_field, timestamp_field):
    """Return exact totals and the most recent rows within each child partition."""
    child_key = F(child_field)
    recent_order = [F(timestamp_field).desc(), F("pk").desc()]
    activities = query.annotate(
        summary_child=child_key,
        summary_count=Window(Count("pk"), partition_by=child_key),
        summary_rank=Window(RowNumber(), partition_by=child_key, order_by=recent_order),
    ).filter(summary_rank__lte=DETAIL_LIMIT).order_by(child_field, *recent_order)
    groups = {}
    for activity in activities:
        groups.setdefault(activity.summary_child, {"count": activity.summary_count, "items": []})["items"].append(activity)
    return groups


def _activity_sources(child_ids, first_day, last_day, zone):
    start = timezone.make_aware(datetime.combine(first_day, time.min), zone)
    end = timezone.make_aware(datetime.combine(last_day + timedelta(days=1), time.min), zone)
    return {
        "missions": (
            credited_occurrences(MissionOccurrence.objects.filter(
                child_id__in=child_ids, completed_at__gte=start, completed_at__lt=end,
            )),
            "child_id", "completed_at",
        ),
        "chapters": (
            ChapterCompletion.objects.filter(
                run__child_id__in=child_ids, completed_at__gte=start, completed_at__lt=end,
            ).select_related("chapter__edition"),
            "run__child_id", "completed_at",
        ),
        "campaigns": (
            CampaignRun.objects.filter(
                child_id__in=child_ids, status=CampaignRunStatus.FINISHED,
                finished_at__gte=start, finished_at__lt=end,
            ).select_related("edition"),
            "child_id", "finished_at",
        ),
        "medals": (
            AchievementAward.objects.filter(
                child_id__in=child_ids, granted_at__gte=start, granted_at__lt=end,
            ).select_related("achievement__event"),
            "child_id", "granted_at",
        ),
        "help": (
            MissionHelpRequest.objects.filter(
                occurrence__child_id__in=child_ids, requested_at__gte=start, requested_at__lt=end,
            ),
            "occurrence__child_id", "requested_at",
        ),
    }


def daily_activity(children, day, zone):
    if not children:
        return []
    child_ids = [child.pk for child in children]
    sources = _activity_sources(child_ids, day, day, zone)
    help_requests, _, _ = sources["help"]
    latest_help = help_requests.filter(occurrence_id=OuterRef("pk")).order_by("-requested_at", "-pk")
    helped_missions = MissionOccurrence.objects.filter(child_id__in=child_ids).annotate(
        last_help_at=Subquery(latest_help.values("requested_at")[:1]),
    ).filter(last_help_at__isnull=False)
    sources["help"] = (helped_missions, "child_id", "last_help_at")

    groups = {category: _grouped_activity(*source) for category, source in sources.items()}
    return [
        {
            "child": child,
            **{category: entries.get(child.pk, {"count": 0, "items": []}) for category, entries in groups.items()},
        }
        for child in children
    ]


def weekly_activity(children, first_day, last_day, zone):
    if not children:
        return []
    sources = _activity_sources([child.pk for child in children], first_day, last_day, zone)
    counts = {}
    for category, (query, child_field, timestamp_field) in sources.items():
        counter = Count("occurrence_id", distinct=True) if category == "help" else Count("pk")
        grouped = query.order_by().values(child_field).annotate(
            activity_date=TruncDate(timestamp_field, tzinfo=zone),
        ).values_list(child_field, "activity_date").annotate(total=counter)
        counts[category] = {(child_id, day): total for child_id, day, total in grouped}

    help_requests, child_field, _ = sources["help"]
    weekly_help = dict(help_requests.order_by().values_list(child_field).annotate(
        total=Count("occurrence_id", distinct=True),
    ))
    days = [first_day + timedelta(days=offset) for offset in range((last_day - first_day).days + 1)]
    rows = []
    for child in children:
        activity = [
            {"date": day, **{category: values.get((child.pk, day), 0) for category, values in counts.items()}}
            for day in days
        ]
        totals = {category: sum(entry[category] for entry in activity) for category in counts}
        totals["help"] = weekly_help.get(child.pk, 0)
        rows.append({"child": child, "days": activity, "totals": totals})
    return rows
