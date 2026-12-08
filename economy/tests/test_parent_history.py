from datetime import date, datetime
from datetime import timezone as utc
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from economy.consequences import apply_episode_debit, complete_repair, propose_repair, record_episode
from economy.models import CaregiverProfile, ChildProfile, FamilySettings, LedgerEntry, LedgerKind, PenaltyTemplate
from economy.services import credit_occurrence, post_ledger_entry, reverse_ledger_entry

MONDAY = datetime(2026, 12, 7, 3, tzinfo=utc.utc)
TUESDAY = datetime(2026, 12, 8, 3, tzinfo=utc.utc)
MONDAY_DATE = "2026-12-07"
TUESDAY_DATE = "2026-12-08"


class ParentHistoryTests(TestCase):
    def setUp(self):
        self.child = ChildProfile.objects.create(name="Lia", balance=40, theme_selected=True)
        self.sibling = ChildProfile.objects.create(name="Bia", balance=40, theme_selected=True)
        self.parent = get_user_model().objects.create_user("parent", is_staff=True)
        self.client.force_login(self.parent)
        family = FamilySettings.load()
        family.timezone_name = "America/Sao_Paulo"
        family.save(update_fields=["timezone_name"])
        self.dashboard = reverse("parent_dashboard")

    def history(self, activity, day=None, **filters):
        params = {"history_child": self.child.pk, "history_activity": activity, **filters}
        if day:
            params.update(history_date="custom", history_start=day, history_end=day)
        return self.client.get(self.dashboard, params, HTTP_ACCEPT_LANGUAGE="pt-br")

    def test_xp_is_separate_from_coins_and_reversal(self):
        family = FamilySettings.load()
        family.daily_coin_limit = 5
        family.save(update_fields=["daily_coin_limit"])
        with patch("django.utils.timezone.now", return_value=MONDAY):
            credit = credit_occurrence(
                child=self.child, occurrence_key="mission:123", xp=14, coins=5, description="Missão com XP",
            )
            credit_occurrence(
                child=self.child, occurrence_key="mission:124", xp=0, coins=1, description="Só moedas",
            )
        with patch("django.utils.timezone.now", return_value=TUESDAY):
            reversal = reverse_ledger_entry(entry=credit.coin_entry, actor=self.parent, reason="Ajuste")
        xp = self.history("xp", MONDAY_DATE)
        row, = xp.context["ledger_page"]
        self.assertEqual((row.pk, row.history_type, row.xp), (credit.pk, "xp", 14))
        self.assertContains(xp, "+14 XP")
        self.assertNotContains(xp, "Só moedas")
        coins = self.history("coins", TUESDAY_DATE)
        row, = coins.context["ledger_page"]
        self.assertEqual((row.pk, row.delta, row.reverses_id), (reversal.pk, -5, credit.coin_entry.pk))
        self.assertContains(coins, "Lançamento original")
        self.assertContains(coins, "Missão com XP")
        original_day = self.history("coins", MONDAY_DATE)
        self.assertContains(original_day, "Estornado")
        self.assertCountEqual(
            [(row.requested_delta, row.delta) for row in original_day.context["ledger_page"]], [(5, 5), (1, 0)],
        )
        credit.refresh_from_db()
        self.assertEqual(credit.xp, 14)

    def test_coins_use_recorded_local_date_or_fallback_for_legacy(self):
        instant = MONDAY.replace(hour=2, minute=59)
        with patch("django.utils.timezone.now", return_value=instant):
            later_day = post_ledger_entry(
                child=self.child, delta=2, kind=LedgerKind.ADJUSTMENT, description="Data contábil registrada",
            )
            legacy = LedgerEntry.objects.create(
                child=self.child, delta=3, balance_after=45, kind=LedgerKind.ADJUSTMENT, description="Legado",
            )
        LedgerEntry.objects.filter(pk=later_day.pk).update(local_date=date.fromisoformat(MONDAY_DATE))
        row, = self.history("coins", MONDAY_DATE).context["ledger_page"]
        self.assertEqual(row.pk, later_day.pk)
        self.assertTrue(row.history_day_changed)
        row, = self.history("coins", "2026-12-06").context["ledger_page"]
        self.assertEqual(row.pk, legacy.pk)

    def test_episode_timeline_distinguishes_warning_repair_debit_and_reversal(self):
        penalty = PenaltyTemplate.objects.create(title="Combinado", amount=-4)
        with patch("django.utils.timezone.now", return_value=MONDAY):
            episode = record_episode(
                child=self.child, actor=self.parent, token=uuid4(), category=None,
                reason="Conversar sobre o combinado", warning=True,
            )
            propose_repair(
                child=self.child, actor=self.parent, episode_id=episode.pk, text="Guardar os materiais",
                share_with_child=True,
            )
        with patch("django.utils.timezone.now", return_value=TUESDAY):
            complete_repair(child=self.child, actor=self.parent, episode_id=episode.pk)
            debit = apply_episode_debit(
                child=self.child, actor=self.parent, episode_id=episode.pk, penalty_ids=[penalty.pk],
                reason="Motivo registrado",
            )
            reverse_ledger_entry(entry=debit, actor=self.parent, reason="Revisado")
        first_day = self.history("consequences", MONDAY_DATE)
        self.assertCountEqual(
            [row.history_type for row in first_day.context["ledger_page"]], ["episode", "warning", "repair_proposed"],
        )
        self.assertContains(first_day, f"?episode={episode.pk}")
        last_day = self.history("consequences", TUESDAY_DATE)
        self.assertCountEqual([row.history_type for row in last_day.context["ledger_page"]], ["repair_completed", "ledger", "ledger"])
        self.assertContains(last_day, "Lançamento original")
        self.assertContains(last_day, "Reparação concluída")
        self.assertContains(last_day, "Estorno: Revisado")
        self.assertEqual(self.history("coins").context["ledger_page"].paginator.count, 2)
        self.assertEqual(self.history("consequences").context["ledger_page"].paginator.count, 6)

    def test_reverse_returns_to_active_history_filters(self):
        entry = post_ledger_entry(child=self.child, delta=6, kind=LedgerKind.ADJUSTMENT, description="Ajuste manual")
        response = self.client.post(reverse("parent_reverse_ledger_entry", args=[entry.pk]), {
            "reason": "Conferido", "history_child": self.child.pk, "history_activity": "coins",
            "history_date": "custom", "history_start": MONDAY_DATE, "history_end": TUESDAY_DATE,
            "next": "https://example.invalid/",
        })
        self.assertRedirects(response, (
            f"{self.dashboard}?history_child={self.child.pk}&history_activity=coins&history_date=custom"
            f"&history_start={MONDAY_DATE}&history_end={TUESDAY_DATE}#parent-history"
        ), fetch_redirect_response=False)
        self.assertEqual(LedgerEntry.objects.get(reverses=entry).delta, -6)

    def test_caregiver_history_stays_within_assigned_children(self):
        guest = get_user_model().objects.create_user("caregiver")
        caregiver = CaregiverProfile.objects.create(
            user=guest, label="Cuidadora", login_code="ABCD", access_until=date(2026, 12, 9),
        )
        caregiver.children.add(self.child)
        for child in (self.child, self.sibling):
            credit_occurrence(child=child, occurrence_key=f"mission:{child.pk}", xp=3, coins=0, description=child.name)
        self.client.force_login(guest)
        with patch("django.utils.timezone.now", return_value=MONDAY):
            allowed = self.history("xp")
            self.assertEqual([row.child_id for row in allowed.context["ledger_page"]], [self.child.pk])
            rejected = self.history("xp", history_child=self.sibling.pk)
        self.assertTrue(rejected.context["history_child_error"])
        self.assertEqual(rejected.context["ledger_page"].paginator.count, 0)
