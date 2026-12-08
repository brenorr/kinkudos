from datetime import date, datetime, timedelta
from datetime import timezone as utc
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from economy.models import (
    CaregiverProfile,
    ChildProfile,
    FamilySettings,
    MissionHelpRequest,
    MissionOccurrence,
    MissionStatus,
    Task,
)
from economy.parent_summary import routine_activity
from economy.services import credit_occurrence

ZONE = ZoneInfo("America/Sao_Paulo")
LAST = date(2026, 12, 7)
FIRST = LAST - timedelta(days=27)
FIRST_INSTANT = datetime(2026, 11, 10, 3, tzinfo=utc.utc)
AFTER_LAST = datetime(2026, 12, 8, 3, tzinfo=utc.utc)
NOW = datetime(2026, 12, 7, 17, tzinfo=utc.utc)


class ParentRoutineTests(TestCase):
    def setUp(self):
        self.parent = get_user_model().objects.create_user("parent")
        self.client.force_login(self.parent)
        self.child = ChildProfile.objects.create(name="Lia", theme_selected=True)
        self.sibling = ChildProfile.objects.create(name="Bia", theme_selected=True)
        self.url = reverse("parent_dashboard")
        family = FamilySettings.load()
        family.timezone_name = ZONE.key
        family.save(update_fields=["timezone_name"])

    def occurrence(self, *, child=None, task=None, title="Ler", routine="Manhã", day=LAST, completed_at=None):
        return MissionOccurrence.objects.create(
            child=child or self.child, task=task, title=title, routine=routine, local_date=day, coins=0,
            is_default_slot=False, status=MissionStatus.COMPLETED if completed_at else MissionStatus.AVAILABLE,
            completed_at=completed_at,
        )

    def help(self, occurrence, when):
        MissionHelpRequest.objects.create(occurrence=occurrence, requested_at=when, answered_at=when)

    def test_historical_labels_and_one_help_per_occurrence_with_confirmed_completions(self):
        task = Task.objects.create(title="Nome atual do catálogo", reward=0)
        first = self.occurrence(task=task, title="Nome anterior", routine=" Manhã ", day=FIRST, completed_at=FIRST_INSTANT)
        credit_occurrence(child=self.child, occurrence_key=first.credit_key, xp=0, coins=0, description="Ler")
        current = self.occurrence(task=task, title="Ler história", completed_at=NOW)
        evening = self.occurrence(task=task, title="Ler história", routine="Noite")
        self.occurrence(task=task, title="Data antiga", day=FIRST - timedelta(days=1))
        self.occurrence(task=task, title="Data futura", day=LAST + timedelta(days=1))
        for instant in (FIRST_INSTANT, NOW):
            self.help(first, instant)
        self.help(current, AFTER_LAST)
        self.help(current, FIRST_INSTANT - timedelta(microseconds=1))
        self.help(evening, AFTER_LAST - timedelta(microseconds=1))
        extra = self.occurrence(title="Sem vínculo", routine="")
        self.help(extra, NOW)
        self.occurrence(child=self.sibling, title="Missão de outro perfil", routine="Outra")

        with self.assertNumQueries(1):
            row, sibling = routine_activity([self.child, self.sibling], FIRST, LAST, ZONE)
        morning, night, unassigned = row["routines"]
        self.assertEqual((morning["name"], morning["registered"], morning["completed"], morning["helped"]),
                         ("Manhã", 2, 1, 1))
        self.assertEqual([item["title"] for item in morning["tasks"]], ["Ler história"])
        self.assertEqual((night["name"], night["helped"]), ("Noite", 1))
        self.assertEqual(unassigned["name"], "")
        most_helped, other = row["help_highlights"]
        self.assertEqual((most_helped["title"], most_helped["helped"], most_helped["registered"]), ("Ler história", 2, 3))
        self.assertEqual(other["title"], "Sem vínculo")
        self.assertEqual(sibling["routines"][0]["registered"], 1)
        self.assertEqual(sibling["help_highlights"], [])

    def test_report_respects_selected_child_and_date_and_handles_empty_states(self):
        earlier = LAST - timedelta(days=2)
        occurrence = self.occurrence(title="Organizar a mochila", routine="", day=earlier)
        self.help(occurrence, NOW - timedelta(days=2))
        self.occurrence(child=self.sibling, title="Título de outro perfil", day=earlier)
        params = {"summary-period": "routines", "summary-child": self.child.pk, "summary-date": earlier}
        with patch("django.utils.timezone.now", return_value=NOW):
            response = self.client.get(self.url, params, HTTP_ACCEPT_LANGUAGE="pt-br")
            self.assertContains(response, "Acompanhamento por rotina")
            self.assertContains(response, "Sem rotina")
            self.assertContains(response, "Houve pedido de ajuda em 1 de 1 ocorrências registradas")
            self.assertNotContains(response, "Título de outro perfil")
            self.assertEqual(response.context["summary_routine_start"], earlier - timedelta(days=27))
            self.assertEqual(response.context["summary_day"], earlier)
            self.assertEqual(len(response.context["summary_rows"]), 1)
            default_date = self.client.get(self.url, {**params, "summary-date": ""})
            self.assertEqual(default_date.context["summary_form"]["date"].value(), LAST.isoformat())
            empty = self.client.get(self.url, {**params, "summary-date": FIRST}, HTTP_ACCEPT_LANGUAGE="pt-br")
            self.assertContains(empty, "Nenhuma ocorrência de missão registrada neste período.")
            invalid = self.client.get(self.url, {**params, "summary-child": 9999})
            self.assertTrue(invalid.context["summary_form"].errors)
            self.assertIsNone(invalid.context.get("summary_rows"))

    def test_caregiver_cannot_open_the_consolidated_report(self):
        guest = get_user_model().objects.create_user("caregiver")
        caregiver = CaregiverProfile.objects.create(user=guest, login_code="ABCD", label="Temporary", access_until=LAST)
        caregiver.children.add(self.child)
        self.client.force_login(guest)
        with patch("django.utils.timezone.now", return_value=NOW):
            response = self.client.get(self.url, {"summary-period": "routines", "summary-child": self.child.pk})
        self.assertNotContains(response, "Routine activity")
        self.assertIsNone(response.context.get("summary_routines"))
