from datetime import UTC, date, datetime, time
from re import findall
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from economy.models import (
    AssignedTask,
    AssignedTaskBatch,
    AssignedTaskStatus,
    CaregiverProfile,
    ChildProfile,
    FamilySettings,
    MissionOccurrence,
    MissionStatus,
    Task,
)

DAY = date(2026, 12, 8)


class AssignmentCalendarTests(TestCase):
    def setUp(self):
        self.parent = get_user_model().objects.create_user("guardian")
        self.child = ChildProfile.objects.create(name="Lívia", theme_selected=True)
        self.other = ChildProfile.objects.create(name="Bia", theme_selected=True)
        self.task = Task.objects.create(title="Tarefa de catálogo", reward=2)
        self.url = reverse("parent_calendar_export")
        self.dashboard = reverse("parent_dashboard")
        self.set_zone("America/Sao_Paulo")
        self.client.force_login(self.parent)

    def set_zone(self, zone):
        family = FamilySettings.load()
        family.timezone_name = zone
        family.save(update_fields=["timezone_name"])

    def assign(self, title, *, day=DAY, child=None, legacy=False, assignment_status=AssignedTaskStatus.PENDING, **fields):
        child = child or self.child
        occurrence = None
        if not legacy:
            occurrence = MissionOccurrence.objects.create(
                child=child, local_date=day, title=title, coins=8, xp=10,
                instructions="Instruções privadas", is_default_slot=False, **fields,
            )
        batch = AssignedTaskBatch.objects.create(child=child, assigned_by=self.parent, assigned_on=day)
        return AssignedTask.objects.create(
            batch=batch, occurrence=occurrence, title_snapshot=title, reward_snapshot=8,
            status=assignment_status, note_snapshot="Anotação privada",
        )

    def params(self, **fields):
        return {f"calendar-{key}": value for key, value in {
            "child": self.child.pk, "start": DAY.isoformat(), "end": DAY.isoformat(), **fields,
        }.items()}

    def download(self, **fields):
        response = self.client.get(self.url, self.params(**fields), HTTP_ACCEPT_LANGUAGE="pt-br")
        self.assertEqual(response.status_code, 200)
        return response, b"".join(response.streaming_content)

    def test_period_and_child_scope_excludes_cancelled_surrogates_and_catalog(self):
        self.assign("No início", day=date(2026, 12, 7))
        self.assign("No fim")
        self.assign("Legada", legacy=True)
        self.assign("Depois", day=date(2026, 12, 9))
        self.assign("Da Bia", child=self.other)
        self.assign("Cancelada", assignment_status=AssignedTaskStatus.CANCELLED)
        self.assign("Pulada", status=MissionStatus.SKIPPED)
        self.assign("Ocorrência cancelada", status=MissionStatus.CANCELLED)
        mismatched = self.assign("Vínculo inconsistente")
        MissionOccurrence.objects.filter(pk=mismatched.occurrence_id).update(child=self.other)
        MissionOccurrence.objects.create(
            child=self.child, task=self.task, local_date=DAY, title="Catálogo sem atribuição", coins=1,
        )
        response, content = self.download(start="2026-12-07", include_titles="on")
        self.assertEqual(response["Content-Type"], "text/calendar; charset=utf-8")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="calendario-kinkudos.ics"')
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(content.count(b"BEGIN:VEVENT\r\n"), 3)
        self.assertCountEqual(findall(rb"DTSTART;VALUE=DATE:(\d+)", content), [b"20261207", b"20261208", b"20261208"])
        text = content.decode()
        for title in ("No início", "No fim", "Legada"):
            self.assertIn(f"SUMMARY:{title}\r\n", text)
        for title in ("Depois", "Da Bia", "Cancelada", "Pulada", "Ocorrência cancelada", "Catálogo", "Vínculo"):
            self.assertNotIn(title, text)

    def test_sao_paulo_midnight_and_deadline_with_discreet_default(self):
        self.assign("Missão às 23h30", suggested_at=time(23, 30), deadline=datetime(2026, 12, 9, 2, 45, tzinfo=UTC))
        self.assign("Prazo particular", deadline=datetime(2026, 12, 9, 2, 59, tzinfo=UTC))
        self.assign("Segredo", is_surprise=True)
        _, content = self.download()
        text = content.decode()
        self.assertIn("DTSTART:20261209T023000Z\r\nSUMMARY:Rotina familiar", text)
        self.assertIn("DTSTART:20261209T025900Z\r\nSUMMARY:Prazo: Rotina familiar", text)
        self.assertIn("DTSTART;VALUE=DATE:20261208", text)
        self.assertNotIn("DTEND", text)
        for private in ("Missão às", "Prazo particular", "Segredo", "Lívia", "Instruções privadas", "Anotação privada"):
            self.assertNotIn(private, text)
        _, titled = self.download(include_titles="on")
        self.assertNotIn(b"Segredo", titled)
        self.assertIn(b"SUMMARY:Prazo: Prazo particular", titled)
        self.assertEqual(findall(rb"UID:.+", content), findall(rb"UID:.+", titled))

    def test_daylight_saving_and_stable_uid_with_folded_unicode_lines(self):
        self.set_zone("America/New_York")
        title = "Aprender, música; e histórias\n" + "Á" * 70 + "\\"
        self.assign(title, day=date(2026, 7, 10), suggested_at=time(8))
        self.assign("Inverno", suggested_at=time(8))
        _, content = self.download(start="2026-07-10", include_titles="on")
        self.assertIn(b"DTSTART:20260710T120000Z", content)
        self.assertIn(b"DTSTART:20261208T130000Z", content)
        for line in content.split(b"\r\n"):
            self.assertLessEqual(len(line), 75)
            line.decode("utf-8")
        self.assertIn(
            ("SUMMARY:Aprender\\, música\\; e histórias\\n" + "Á" * 70 + "\\\\").encode(),
            content.replace(b"\r\n ", b""),
        )
        _, repeated = self.download(start="2026-07-10", include_titles="on")
        self.assertEqual(content, repeated)

    def test_empty_and_invalid_filters_never_download(self):
        response = self.client.get(self.url, self.params(), HTTP_ACCEPT_LANGUAGE="pt-br", follow=True)
        self.assertContains(response, "Nenhuma missão atribuída neste período.")
        self.assertContains(response, "calendar-child")
        self.assertNotIn("Content-Disposition", response)
        for fields in ({"child": ""}, {"start": ""}, {"end": "2026-12-07"}, {"start": "2026-02-30"}):
            self.assertEqual(self.client.get(self.url, self.params(**fields)).status_code, 400)
        self.other.is_active = False
        self.other.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(self.url, self.params(child=self.other.pk)).status_code, 404)

    def test_responsible_dashboard_has_form_and_caregiver_cannot_download(self):
        self.assign("Missão")
        dashboard = self.client.get(
            self.dashboard, {"history_child": self.child.pk}, HTTP_ACCEPT_LANGUAGE="pt-br",
        )
        self.assertContains(dashboard, self.url)
        self.assertContains(dashboard, "Incluir títulos das missões")
        self.assertEqual(dashboard.context["calendar_form"]["child"].value(), str(self.child.pk))

        self.client.logout()
        self.assertEqual(self.client.get(self.url, self.params()).status_code, 302)
        guest = get_user_model().objects.create_user("guest")
        caregiver = CaregiverProfile.objects.create(
            user=guest, label="Guest", login_code="ABCD", access_until=date(2026, 12, 9),
        )
        caregiver.children.add(self.child)
        self.client.force_login(guest)
        with patch("django.utils.timezone.now", return_value=datetime(2026, 12, 8, 12, tzinfo=UTC)):
            self.assertNotContains(self.client.get(self.dashboard), self.url)
            self.assertRedirects(
                self.client.get(self.url, self.params()), self.dashboard, fetch_redirect_response=False,
            )
