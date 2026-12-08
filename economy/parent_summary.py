from datetime import datetime, time, timedelta

from django import forms
from django.db.models import Count, F, OuterRef, Subquery, Window
from django.db.models.functions import RowNumber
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


class DailySummaryForm(StyledFormMixin, forms.Form):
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


def daily_activity(children, day, zone):
    if not children:
        return []
    start = timezone.make_aware(datetime.combine(day, time.min), zone)
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min), zone)
    child_ids = [child.pk for child in children]
    occurrences = MissionOccurrence.objects.filter(child_id__in=child_ids)
    help_requests = MissionHelpRequest.objects.filter(
        occurrence_id=OuterRef("pk"), requested_at__gte=start, requested_at__lt=end,
    ).order_by("-requested_at", "-pk")
    # Group help requests by occurrence before applying the daily detail limit.
    helped_missions = occurrences.annotate(
        last_help_at=Subquery(help_requests.values("requested_at")[:1]),
    ).filter(last_help_at__isnull=False)
    groups = {
        "missions": _grouped_activity(
            credited_occurrences(occurrences.filter(completed_at__gte=start, completed_at__lt=end)),
            "child_id", "completed_at",
        ),
        "chapters": _grouped_activity(
            ChapterCompletion.objects.filter(
                run__child_id__in=child_ids, completed_at__gte=start, completed_at__lt=end,
            ).select_related("chapter__edition"),
            "run__child_id", "completed_at",
        ),
        "campaigns": _grouped_activity(
            CampaignRun.objects.filter(
                child_id__in=child_ids, status=CampaignRunStatus.FINISHED,
                finished_at__gte=start, finished_at__lt=end,
            ).select_related("edition"),
            "child_id", "finished_at",
        ),
        "medals": _grouped_activity(
            AchievementAward.objects.filter(
                child_id__in=child_ids, granted_at__gte=start, granted_at__lt=end,
            ).select_related("achievement__event"),
            "child_id", "granted_at",
        ),
        "help": _grouped_activity(helped_missions, "child_id", "last_help_at"),
    }
    return [
        {
            "child": child,
            **{category: entries.get(child.pk, {"count": 0, "items": []}) for category, entries in groups.items()},
        }
        for child in children
    ]
