from django import forms
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from economy import achievements
from economy.forms import StyledFormMixin
from economy.models import (
    Achievement,
    AchievementEvent,
    AchievementKind,
    ChapterCompletion,
    LevelUnlock,
    RequestStatus,
    StoryStatus,
    UnlockKind,
)


class EvidenceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.title if hasattr(obj, "title") else obj.chapter.display_title


class AchievementClaimForm(StyledFormMixin, forms.Form):
    achievement = forms.ModelChoiceField(queryset=Achievement.objects.none(), label=_("Achievement"))
    note = forms.CharField(label=_("What would you like to recognize?"), max_length=240, widget=forms.Textarea(attrs={"rows": 3}))
    mission = EvidenceField(queryset=None, label=_("Completed mission"), required=False)
    chapter = EvidenceField(queryset=None, label=_("Completed chapter"), required=False)
    story = EvidenceField(queryset=None, label=_("Finished RPG session"), required=False)

    def __init__(self, child, *args, **kwargs):
        super().__init__(*args, **kwargs)
        claims = child.achievement_claims.all()
        current = achievements.catalog(child).values("pk")
        definitions = Achievement.objects.filter(
            Q(pk__in=current) | Q(pk__in=claims.filter(status=RequestStatus.NEEDS_CHANGES).values("achievement_id")),
            kind__in=(AchievementKind.SPECIAL, AchievementKind.COOPERATIVE),
        ).exclude(pk__in=claims.exclude(status=RequestStatus.NEEDS_CHANGES).values("achievement_id"))
        granted = child.achievement_awards.values_list("key", flat=True)
        granted_keys = set(granted)
        available = [definition.pk for definition in definitions if achievements.key(definition) not in granted_keys]
        self.has_available_medals = bool(available)
        choice_filter = Q(pk__in=available)
        if self.is_bound:
            # A repeated submission can return the claim that was already recorded.
            previous = claims.exclude(status=RequestStatus.NEEDS_CHANGES).values("achievement_id")
            choice_filter |= Q(pk__in=previous)
        self.fields["achievement"].queryset = Achievement.objects.filter(choice_filter)
        self.fields["achievement"].label_from_instance = lambda definition: definition.display_title
        self.fields["mission"].queryset = achievements.credited_missions(child).order_by("-local_date", "-pk")
        self.fields["chapter"].queryset = ChapterCompletion.objects.filter(run__child=child).select_related("chapter__edition")
        self.fields["story"].queryset = child.story_sessions.filter(status=StoryStatus.FINISHED)


class MedalForm(StyledFormMixin, forms.Form):
    token = forms.UUIDField(widget=forms.HiddenInput)
    title = forms.CharField(label=_("Medal name"), max_length=100)
    reward = forms.ModelChoiceField(
        queryset=LevelUnlock.objects.filter(kind=UnlockKind.COSMETIC, is_active=True),
        label=_("Optional cosmetic reward"), required=False,
    )


class EventForm(MedalForm):
    field_order = ["event", "event_title", "starts_on", "ends_on", "title", "kind", "target", "reward"]

    event = forms.ModelChoiceField(
        queryset=AchievementEvent.objects.all(), label=_("Existing edition"), required=False,
        help_text=_("Choose an edition to add a medal, or enter dates to create one."),
    )
    event_title = forms.CharField(label=_("Event name"), max_length=100, required=False)
    starts_on = forms.DateField(label=_("Starts on"), widget=forms.DateInput(attrs={"type": "date"}), required=False)
    ends_on = forms.DateField(label=_("Ends on"), widget=forms.DateInput(attrs={"type": "date"}), required=False)
    kind = forms.ChoiceField(label=_("Activity"), choices=[
        (AchievementKind.MISSIONS, AchievementKind.MISSIONS.label),
        (AchievementKind.CHAPTERS, AchievementKind.CHAPTERS.label),
    ])
    target = forms.IntegerField(label=_("Activities needed"), min_value=1, max_value=1000)

    def clean(self):
        data = super().clean()
        if not data.get("event"):
            start, end = data.get("starts_on"), data.get("ends_on")
            if not (start and end and data.get("event_title")):
                raise forms.ValidationError(_("Enter a name and dates for the new edition."))
            if start > end:
                self.add_error("ends_on", _("The end date must be on or after the start date."))
        return data


class PersonalAchievementForm(MedalForm):
    field_order = ["child", "title", "description", "note", "reward"]

    child = forms.ModelChoiceField(queryset=None, label=_("Child"))
    description = forms.CharField(label=_("Medal description"), max_length=240, required=False)
    note = forms.CharField(label=_("What would you like to recognize?"), max_length=240, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, children, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["child"].queryset = children


class AchievementDecisionForm(StyledFormMixin, forms.Form):
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1)
    action = forms.ChoiceField(label=_("Decision"), choices=[
        ("", "---------"),
        ("approve", _("Approve")), ("revise", _("Ask to improve")), ("reject", _("Reject")),
    ])
    feedback = forms.CharField(label=_("Feedback for the child"), max_length=240, required=False)
    praise = forms.CharField(label=_("Optional praise for the guardian wall"), max_length=240, required=False)

    def clean(self):
        data = super().clean()
        if data.get("action") == "revise" and not data.get("feedback"):
            self.add_error("feedback", _("Describe what the child can add or clarify."))
        return data
