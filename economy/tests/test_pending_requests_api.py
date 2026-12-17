import hashlib
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from economy.models import (
    AttemptCounter,
    ChildProfile,
    PendingRequestsToken,
    SecurityAuditEvent,
    Task,
    TaskClaim,
)
from economy.rate_limit import key_hash


class PendingRequestsApiTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user("admin", is_staff=True)
        self.client.force_login(self.admin)
        self.endpoint = reverse("pending_requests_api")
        self.settings_page = reverse("parent_integration_tokens")

    def issue(self):
        response = self.client.post(self.settings_page, {"label": "Home Assistant"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        return response.context["secret"]

    def read(self, secret):
        return Client().get(self.endpoint, HTTP_AUTHORIZATION=f"Bearer {secret}")

    def test_token_is_shown_once_and_matches_the_dashboard_count(self):
        secret = self.issue()
        self.assertEqual(PendingRequestsToken.objects.get().digest, hashlib.sha256(secret.encode()).hexdigest())
        self.assertNotContains(self.client.get(self.settings_page), secret)
        self.assertEqual(self.read(secret).json(), {"pending_count": 0})
        child = ChildProfile.objects.create(name="Private child", theme_selected=True)
        task = Task.objects.create(title="Private task", reward=1)
        TaskClaim.objects.create(child=child, task=task, task_title=task.title, reward_snapshot=1)
        dashboard = self.client.get(reverse("parent_pending_state"))
        response = self.read(secret)
        self.assertEqual(response.json(), {"pending_count": dashboard.json()["count"]})
        self.assertEqual(response.json()["pending_count"], 1)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.get(self.endpoint).status_code, 401)

    def test_revocation_is_idempotent_and_replacement_recovers_access(self):
        secret = self.issue()
        token = PendingRequestsToken.objects.get()
        endpoint = reverse("parent_revoke_integration_token", args=[token.pk])
        for _ in range(2):
            self.assertRedirects(self.client.post(endpoint), self.settings_page)
        denied = self.read(secret)
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(denied["WWW-Authenticate"], "Bearer")
        audit = SecurityAuditEvent.objects.filter(action=SecurityAuditEvent.Action.INTEGRATION_TOKEN_REVOKED)
        self.assertEqual(list(audit.values_list("detail", flat=True)), [str(token.pk)])
        self.assertEqual(self.read(self.issue()).json(), {"pending_count": 0})

    def test_expiration_rate_limit_and_admin_permissions(self):
        secret = self.issue()
        token = PendingRequestsToken.objects.get()
        now = timezone.now()
        AttemptCounter.objects.create(
            scope=AttemptCounter.Scope.PENDING_API_TOKEN,
            key_hash=key_hash(AttemptCounter.Scope.PENDING_API_TOKEN, str(token.pk)),
            window_start=now.replace(second=0, microsecond=0),
            count=60,
        )
        with patch("economy.views.integrations.timezone.now", return_value=now):
            limited = self.read(secret)
        self.assertEqual(limited.status_code, 429)
        self.assertGreater(int(limited["Retry-After"]), 0)
        PendingRequestsToken.objects.filter(pk=token.pk).update(expires_at=now)
        self.assertEqual(self.read(secret).status_code, 401)
        self.client.force_login(get_user_model().objects.create_user("ordinary-parent"))
        self.assertEqual(self.client.post(self.settings_page, {"label": "Forbidden"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("parent_revoke_integration_token", args=[token.pk])).status_code, 404)
