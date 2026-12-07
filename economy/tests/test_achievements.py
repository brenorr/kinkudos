from datetime import date, datetime, timedelta
from datetime import timezone as utc
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from economy import achievements, campaigns, missions
from economy.models import (
    Achievement,
    AchievementEvent,
    AchievementKind,
    CampaignEdition,
    CaregiverProfile,
    ChapterCompletion,
    ChildProfile,
    FamilySettings,
    LevelUnlock,
    MissionKind,
    MissionOccurrence,
    MissionStatus,
    PracticeSkill,
    RequestStatus,
)
from economy.progression import xp_total
from economy.services import approve_task_claim


class AchievementTests(TestCase):
    def setUp(self):
        self.child = ChildProfile.objects.create(name="Lia", balance=15, theme_selected=True)
        self.guardian = get_user_model().objects.create_user("guardian")
        self.guardian_client = Client()
        self.guardian_client.force_login(self.guardian)
        self.url = reverse("child_achievements")
        session = self.client.session
        session["child_id"] = self.child.pk
        session.save()

    def mission(self, *, child=None, local_date=None, finish=True, requires_approval=False, **kwargs):
        occurrence = MissionOccurrence.objects.create(
            child=child or self.child, title="Mochila", local_date=local_date or timezone.localdate(),
            coins=0, xp=100, requires_approval=requires_approval, **kwargs,
        )
        if finish:
            missions.submit_mission(child=occurrence.child, occurrence=occurrence)
        return occurrence

    def test_history_zero_coins_and_only_confirmed_occurrences(self):
        self.mission(status=MissionStatus.COMPLETED, finish=False)
        missions_pending = self.mission(finish=False)
        for _index in range(3):
            self.mission(practice_skills=[PracticeSkill.ORGANIZATION])
        achievements.reconcile(self.child.pk)
        achievements.reconcile(self.child.pk)
        self.assertEqual(set(self.child.achievement_awards.values_list("achievement__code", flat=True)), {
            "first-mission", "practice-organization", "explorer",
        })
        award = self.child.achievement_awards.get(achievement__code="first-mission")
        self.assertEqual(award.reference["count"], 3)
        self.assertContains(self.client.get(self.url + f"?celebrate={award.pk}"), "You earned the medal First mission!")
        self.assertEqual(xp_total(self.child), 300)
        self.child.refresh_from_db()
        missions_pending.refresh_from_db()
        self.assertEqual(self.child.balance, 15)
        self.assertEqual(missions_pending.status, MissionStatus.AVAILABLE)
        self.assertEqual(list(self.child.ledger_entries.values_list("delta", flat=True)), [0, 0, 0])

    def test_mission_hook_reconciles_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.mission()
            self.assertFalse(self.child.achievement_awards.exists())
        self.assertTrue(self.child.achievement_awards.filter(achievement__code="first-mission").exists())

    def test_cooperative_revision_stale_and_duplicate_approval(self):
        medal = Achievement.objects.get(code="family-adventure")
        other = ChildProfile.objects.create(name="Bia")
        foreign = self.mission(child=other, mission_kind=MissionKind.COOPERATIVE, cooperative_participants="Bia e João")
        mission = self.mission(mission_kind=MissionKind.COOPERATIVE)
        payload = {"achievement": medal.pk, "note": "Organizamos a mochila em família"}
        self.assertContains(self.client.post(self.url, {**payload, "mission": foreign.pk}), "Select a valid choice")
        self.assertContains(self.client.post(self.url, {**payload, "mission": mission.pk}), "with participants recorded")
        mission.cooperative_participants = "Lia e João"
        mission.save(update_fields=["cooperative_participants"])
        with patch("economy.push.notify_achievement_claim") as sent, self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(self.url, {**payload, "mission": mission.pk}), self.url,
                                 fetch_redirect_response=False)
            self.assertRedirects(self.client.post(self.url, {**payload, "mission": mission.pk}), self.url,
                                 fetch_redirect_response=False)
        claim = self.child.achievement_claims.get()
        sent.assert_called_once_with(claim.pk, 1)
        review_url = reverse("parent_achievement_decision", args=[claim.pk])
        self.assertContains(self.guardian_client.get(reverse("parent_dashboard")), review_url)
        self.assertContains(self.guardian_client.get(review_url), "Lia e João")
        self.guardian_client.post(review_url, {"revision": 1, "action": "revise", "feedback": "O que você fez?"})
        self.assertContains(self.client.get(self.url), "O que você fez?")
        self.client.post(self.url, {**payload, "mission": mission.pk, "note": "Guardei os livros."})
        self.guardian_client.post(review_url, {"revision": 1, "action": "approve"})
        claim.refresh_from_db()
        self.assertEqual((claim.revision, claim.status), (2, RequestStatus.PENDING))
        with patch("economy.push.notify_achievement_decision") as sent, self.captureOnCommitCallbacks(execute=True):
            for _retry in range(2):
                self.guardian_client.post(review_url, {"revision": 2, "action": "approve", "praise": "Bom trabalho!"})
        sent.assert_called_once_with(claim.pk, 2)
        self.assertEqual(self.child.achievement_awards.filter(achievement=medal).count(), 1)
        self.assertEqual(self.child.guardian_messages.get().text, "Bom trabalho!")
        self.assertEqual(xp_total(self.child), 100)
        self.assertEqual(self.child.ledger_entries.count(), 1)

    def test_guardian_proposes_and_keeps_existing_cosmetic(self):
        shop_item = LevelUnlock.objects.filter(kind="cosmetic").first()
        grant, _ = self.child.unlock_grants.get_or_create(unlock=shop_item)
        data = {
            "action": "personal", "personal-token": uuid4(), "personal-child": self.child.pk,
            "personal-title": "Livro de pistas", "personal-note": "Inventou três pistas", "personal-reward": shop_item.pk,
        }
        page = reverse("parent_achievements")
        self.assertContains(self.guardian_client.get(page), "Propose an achievement")
        first = self.guardian_client.post(page, data)
        second = self.guardian_client.post(page, data)
        self.assertEqual(first.status_code, 302)
        self.assertEqual(first.url, second.url)
        caregiver_user = get_user_model().objects.create_user("temporary")
        caregiver = CaregiverProfile.objects.create(
            user=caregiver_user, login_code="ABCD", label="Temporary", access_until=timezone.localdate() + timedelta(days=1),
        )
        caregiver.children.add(self.child)
        guest = Client()
        guest.force_login(caregiver_user)
        self.assertNotContains(guest.get(reverse("parent_dashboard")), "Livro de pistas")
        self.assertRedirects(guest.post(first.url, {"revision": 1, "action": "approve"}), reverse("parent_dashboard"),
                             fetch_redirect_response=False)
        self.guardian_client.post(first.url, {"revision": 1, "action": "approve"})
        grant.refresh_from_db()
        self.assertIsNone(grant.achievement_award_id)
        self.assertEqual(self.child.unlock_grants.get(unlock=shop_item), grant)
        self.assertEqual(self.child.achievement_awards.get().achievement.title, "Livro de pistas")
        self.assertFalse(self.child.ledger_entries.exists())

    def test_event_mission_uses_occurrence_date_even_if_approved_later(self):
        page = reverse("parent_achievements")
        token = uuid4()
        data = {
            "action": "event", "event-token": token, "event-event_title": "Festival",
            "event-starts_on": "2026-12-04", "event-ends_on": "2026-12-04", "event-title": "Lanterna",
            "event-kind": AchievementKind.MISSIONS, "event-target": 1,
        }
        for _retry in range(2):
            self.assertRedirects(self.guardian_client.post(page, data), page, fetch_redirect_response=False)
        self.assertEqual(AchievementEvent.objects.count(), 1)
        medal = Achievement.objects.get(code=f"event-{token}")
        with patch("django.utils.timezone.now", return_value=datetime(2026, 12, 5, 15, tzinfo=utc.utc)):
            self.mission(local_date=date(2026, 12, 5))
        with patch("django.utils.timezone.now", return_value=datetime(2026, 12, 4, 15, tzinfo=utc.utc)):
            mission = self.mission(local_date=date(2026, 12, 4), finish=False, requires_approval=True)
            claim = missions.submit_mission(child=self.child, occurrence=mission)
        achievements.reconcile(self.child.pk)
        self.assertFalse(self.child.achievement_awards.filter(achievement=medal).exists())
        with patch("django.utils.timezone.now", return_value=datetime(2026, 12, 7, 15, tzinfo=utc.utc)):
            with self.captureOnCommitCallbacks(execute=True):
                approve_task_claim(claim=claim, actor=self.guardian)
        self.assertTrue(self.child.achievement_awards.filter(achievement=medal).exists())
        self.assertContains(self.client.get(self.url), "Festival")

    def test_chapter_event_uses_sao_paulo_at_the_utc_boundary(self):
        family = FamilySettings.load()
        family.timezone_name = "America/Sao_Paulo"
        family.save(update_fields=["timezone_name"])
        edition = CampaignEdition.objects.get(is_builtin=True)
        run = campaigns.start_run(child=self.child, edition=edition)
        first, second = edition.chapters.all()
        for chapter, hour in ((first, 2), (second, 3)):
            instant = datetime(2026, 12, 5, hour, 0, tzinfo=utc.utc)
            with patch("django.utils.timezone.now", return_value=instant):
                ChapterCompletion.objects.create(run=run, chapter=chapter)
        for day in (4, 5):
            event = AchievementEvent.objects.create(
                title="Festival", starts_on=date(2026, 12, day), ends_on=date(2026, 12, day),
            )
            Achievement.objects.create(code=f"festival-{day}", title="Lanterna", kind=AchievementKind.CHAPTERS, event=event)
        achievements.reconcile(self.child.pk)
        self.assertEqual(
            set(self.child.achievement_awards.filter(achievement__event__isnull=False)
                .values_list("achievement__code", flat=True)),
            {"festival-4", "festival-5"},
        )
        self.assertTrue(self.child.achievement_awards.filter(achievement__code="first-adventure").exists())
