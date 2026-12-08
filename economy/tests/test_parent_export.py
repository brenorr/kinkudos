import csv
from datetime import date, datetime, timedelta
from datetime import timezone as utc
from io import StringIO
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from economy.consequences import record_episode
from economy.models import (
    CaregiverProfile,
    ChildProfile,
    FamilySettings,
    LedgerEntry,
    LedgerKind,
    RequestStatus,
    Task,
    TaskClaim,
)
from economy.services import credit_occurrence, post_ledger_entry, reverse_ledger_entry

MIDNIGHT = datetime(2026, 12, 8, 3, 0, tzinfo=utc.utc)


class ParentExportTests(TestCase):
    def setUp(self):
        self.parent = get_user_model().objects.create_user("responsavel", is_staff=True)
        self.child = ChildProfile.objects.create(name="Lívia", balance=50, theme_selected=True)
        self.sibling = ChildProfile.objects.create(name="Outra criança", theme_selected=True)
        self.export_url = reverse("parent_history_export")
        self.dashboard_url = reverse("parent_dashboard")
        self.client.force_login(self.parent)
        family = FamilySettings.load()
        family.timezone_name = "America/Sao_Paulo"
        family.save(update_fields=["timezone_name"])

    def download(self, params=None):
        response = self.client.get(self.export_url, params or {}, HTTP_ACCEPT_LANGUAGE="pt-br")
        self.assertEqual(response.status_code, 200)
        data = b"".join(response.streaming_content)
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        return response, list(csv.reader(StringIO(data.decode("utf-8-sig"), newline="")))

    def test_csv_reuses_local_dates_from_history_and_keeps_signed_reversals(self):
        with patch("django.utils.timezone.now", return_value=MIDNIGHT - timedelta(minutes=1)):
            credit = credit_occurrence(
                child=self.child, occurrence_key="mission:100", xp=20, coins=5, description="Anotação privada",
            )
            LedgerEntry.objects.create(
                child=self.child, delta=3, balance_after=58, kind=LedgerKind.ADJUSTMENT, description="Legado",
            )
        with patch("django.utils.timezone.now", return_value=MIDNIGHT):
            reverse_ledger_entry(entry=credit.coin_entry, actor=self.parent, reason="Justificativa privada")
            post_ledger_entry(child=self.sibling, delta=12, kind=LedgerKind.ADJUSTMENT, description="Outro perfil")
        filters = {"history_child": self.child.pk, "history_start": "2026-12-07", "history_end": "2026-12-08"}
        response, rows = self.download(filters)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn('attachment; filename="historico-kinkudos.csv"', response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(rows[0], ["Data", "Criança", "Categoria", "XP", "Moedas"])
        self.assertCountEqual(rows[1:], [
            ["2026-12-07", self.child.name, "Tarefa", "", "5"],
            ["2026-12-07", self.child.name, "XP recebido", "20", ""],
            ["2026-12-07", self.child.name, "Ajuste", "", "3"],
            ["2026-12-08", self.child.name, "Estorno", "", "-5"],
        ])
        _, xp = self.download({**filters, "history_activity": "xp", "history_end": "2026-12-07"})
        self.assertEqual(xp[1:], [["2026-12-07", self.child.name, "XP recebido", "20", ""]])

    def test_download_link_and_export_ignore_history_page(self):
        for _ in range(12):
            post_ledger_entry(child=self.child, delta=1, kind=LedgerKind.ADJUSTMENT, description="Evento")
        params = {"history_child": self.child.pk, "history_activity": "coins", "history_date": "week"}
        dashboard = self.client.get(self.dashboard_url, {**params, "history_page": 2, "summary-period": "week"})
        self.assertContains(dashboard, self.export_url + "?" + urlencode(params).replace("&", "&amp;"))
        self.assertEqual(len(dashboard.context["ledger_page"]), 2)
        _, rows = self.download({**params, "history_page": 2})
        self.assertEqual(len(rows), 13)

    def test_csv_sanitizes_names_and_excludes_notes_evidence_and_private_text(self):
        dangerous_name = '\u200b ＝SUM(1,2) "teste"'
        ChildProfile.objects.filter(pk=self.child.pk).update(name=dangerous_name)
        task = Task.objects.create(title="Tarefa", reward=0)
        TaskClaim.objects.create(
            child=self.child, task=task, task_title="Título privado", reward_snapshot=0,
            status=RequestStatus.REJECTED, child_note="Observação privada", rejection_reason="Motivo privado",
            evidence_image="evidence/privada.webp", decided_by=self.parent, decided_at=MIDNIGHT,
        )
        record_episode(child=self.child, actor=self.parent, token=uuid4(), category=None,
                       reason="Relato privado", warning=True)
        inactive = ChildProfile.objects.create(name="Perfil inativo", is_active=False)
        post_ledger_entry(child=inactive, delta=1, kind=LedgerKind.ADJUSTMENT, description="Movimento inativo")
        _, rows = self.download()
        self.assertEqual(len(rows), 4)
        for row in rows[1:]:
            self.assertEqual(row[1], "'" + dangerous_name)
            self.assertEqual(row[3:], ["", ""])
        self.assertCountEqual([row[2] for row in rows[1:]], ["Advertência", "Episódio registrado", "Tarefa rejeitada"])
        content = str(rows)
        for private in ("Observação privada", "Relato privado", "privada.webp", "responsavel", "Perfil inativo"):
            self.assertNotIn(private, content)

    def test_invalid_scope_and_filters_do_not_return_files(self):
        inactive = ChildProfile.objects.create(name="Arquivada", is_active=False)
        invalid_child = self.client.get(self.export_url, {"history_child": inactive.pk})
        self.assertEqual(invalid_child.status_code, 404)
        for params in (
            {"history_start": "2026-12-08", "history_end": "2026-12-07"},
            {"history_date": "inventado"},
            {"history_activity": "inventado"},
        ):
            response = self.client.get(self.export_url, params)
            self.assertEqual(response.status_code, 400)
            self.assertNotIn("Content-Disposition", response)

    def test_authentication_and_full_account_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.export_url).status_code, 302)
        caregiver_user = get_user_model().objects.create_user("temporary")
        caregiver = CaregiverProfile.objects.create(user=caregiver_user, label="Temporary", login_code="ABCD",
                                                   access_until=date(2026, 12, 9))
        caregiver.children.add(self.child)
        self.client.force_login(caregiver_user)
        with patch("django.utils.timezone.now", return_value=MIDNIGHT):
            self.assertNotContains(self.client.get(self.dashboard_url), self.export_url)
            response = self.client.get(self.export_url, {"history_child": self.child.pk})
        self.assertRedirects(response, self.dashboard_url, fetch_redirect_response=False)
        self.assertNotIn("Content-Disposition", response)
