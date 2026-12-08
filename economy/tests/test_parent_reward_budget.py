from datetime import date, datetime
from datetime import timezone as utc
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from economy.models import CaregiverProfile, ChildProfile, FamilySettings, RequestStatus, Reward, RewardRequest
from economy.services import approve_reward_request, reverse_ledger_entry, submit_reward_request
from economy.shops import fulfill_real_reward

LAST_IN_AUGUST = datetime(2026, 9, 1, 2, 59, tzinfo=utc.utc)
FIRST_IN_SEPTEMBER = datetime(2026, 9, 1, 3, tzinfo=utc.utc)


class ParentRewardBudgetTests(TestCase):
    def setUp(self):
        self.parent = get_user_model().objects.create_user("guardian", is_staff=True)
        self.child = ChildProfile.objects.create(name="Lia", balance=100, theme_selected=True)
        self.sibling = ChildProfile.objects.create(name="Bia", balance=100, theme_selected=True)
        self.family = FamilySettings.load()
        self.family.timezone_name = "America/Sao_Paulo"
        self.family.reward_budget_cents = 10000
        self.family.save(update_fields=["timezone_name", "reward_budget_cents"])
        self.shop_url = reverse("parent_reward_shops")
        self.dashboard_url = reverse("parent_dashboard")
        self.client.force_login(self.parent)

    def test_dashboard_and_shop_show_the_same_local_month_and_financial_commitments(self):
        reward = Reward.objects.create(title="Passeio", cost=10, financial_cost_cents=7500)
        with patch("django.utils.timezone.now", return_value=LAST_IN_AUGUST):
            august = submit_reward_request(child=self.child, reward=reward)
            approve_reward_request(request=august, actor=self.parent)
            dashboard = self.client.get(self.dashboard_url, HTTP_ACCEPT_LANGUAGE="pt-br")
            budget = dashboard.context["reward_budget"]
            self.assertEqual((budget["month"], budget["committed"], budget["available"]),
                             (date(2026, 8, 1), Decimal("75.00"), Decimal("25.00")))
            self.assertContains(dashboard, "Agosto 2026")
            self.assertContains(dashboard, "25,00")
            with self.assertRaisesMessage(ValidationError, "monthly family budget"):
                submit_reward_request(child=self.sibling, reward=reward)

        with patch("django.utils.timezone.now", return_value=FIRST_IN_SEPTEMBER):
            submitted = submit_reward_request(child=self.child, reward=reward)
            before = self.client.get(self.shop_url)
            self.assertEqual(before.context["reward_budget"]["committed"], Decimal("0.00"))
            self.assertEqual(before.context["deliveries_pending"], 1)  # August still needs delivery.
            pending = submit_reward_request(child=self.sibling, reward=reward)
            debit = approve_reward_request(request=submitted, actor=self.parent)
            with self.assertRaisesMessage(ValidationError, "monthly family budget"):
                approve_reward_request(request=pending, actor=self.parent)
            dashboard = self.client.get(self.dashboard_url)
            shop = self.client.get(self.shop_url)
            self.assertEqual(dashboard.context["reward_budget"], shop.context["reward_budget"])
            self.assertEqual(shop.context["reward_budget"]["committed"], Decimal("75.00"))
            self.assertEqual(shop.context["deliveries_pending"], 2)
            reverse_ledger_entry(entry=debit, actor=self.parent, reason="Cancelado")
            approve_reward_request(request=pending, actor=self.parent)
            fulfill_real_reward(pending, self.parent)
            after = self.client.get(self.shop_url, {"delivery": "pending"})
            self.assertEqual(after.context["reward_budget"]["committed"], Decimal("75.00"))
            self.assertEqual([order.pk for order in after.context["orders"]], [august.pk])

    def test_central_form_preserves_budget_states_and_currency_lock(self):
        reward = Reward.objects.create(title="Material", cost=10, financial_cost_cents=5500)
        with patch("django.utils.timezone.now", return_value=FIRST_IN_SEPTEMBER):
            order = submit_reward_request(child=self.child, reward=reward)
            approve_reward_request(request=order, actor=self.parent)
            payload = {"action": "settings", "from_parent_settings": "1", "reward_currency": "BRL"}
            result = self.client.post(self.shop_url, {**payload, "reward_budget_cents": "0"})
            self.assertRedirects(result, self.dashboard_url + "#settings-reward-budget", fetch_redirect_response=False)
            dashboard = self.client.get(self.dashboard_url, HTTP_ACCEPT_LANGUAGE="pt-br")
            budget = dashboard.context["reward_budget"]
            self.assertEqual((budget["limit"], budget["available"], budget["excess"]),
                             (Decimal("0.00"), Decimal("0.00"), Decimal("55.00")))
            self.assertFalse(budget["enabled"])
            self.assertContains(dashboard, "Loja real desativada")
            self.assertContains(dashboard, "55,00 BRL")
            self.assertContains(dashboard, 'href="#settings-server-heading"')
            self.assertContains(dashboard, "?delivery=pending#reward-deliveries")

            self.client.post(self.shop_url, {**payload, "reward_currency": "USD"})
            self.assertEqual(FamilySettings.load().reward_currency, "BRL")
            self.client.post(self.shop_url, {**payload, "reward_budget_cents": ""})
            unlimited = self.client.get(self.dashboard_url, HTTP_ACCEPT_LANGUAGE="pt-br")
            self.assertIsNone(unlimited.context["reward_budget"]["limit"])
            self.assertIsNone(unlimited.context["reward_budget"]["available"])
            self.assertContains(unlimited, "Sem limite definido")

    def test_delivery_filter_survives_confirmation_and_caregivers_cannot_access_budget(self):
        reward = Reward.objects.create(title="Escolher o filme", cost=10)
        order = submit_reward_request(child=self.child, reward=reward)
        approve_reward_request(request=order, actor=self.parent)
        response = self.client.post(reverse("parent_reward_delivery", args=[order.pk, "deliver"]), {"delivery": "pending"})
        self.assertRedirects(response, self.shop_url + "?delivery=pending#reward-deliveries", fetch_redirect_response=False)

        guest = get_user_model().objects.create_user("caregiver")
        caregiver = CaregiverProfile.objects.create(
            user=guest, label="Temporary", login_code="ABCD", access_until=date(2026, 9, 2),
        )
        caregiver.children.add(self.child)
        self.client.force_login(guest)
        with patch("django.utils.timezone.now", return_value=FIRST_IN_SEPTEMBER):
            dashboard = self.client.get(self.dashboard_url)
            self.assertNotContains(dashboard, 'id="settings-reward-budget"')
            refused = self.client.post(self.shop_url, {"action": "settings", "reward_currency": "BRL", "reward_budget_cents": "5"})
            self.assertRedirects(refused, self.dashboard_url, fetch_redirect_response=False)
        self.assertEqual(FamilySettings.load().reward_budget_cents, 10000)
        self.assertEqual(RewardRequest.objects.get(pk=order.pk).status, RequestStatus.APPROVED)
