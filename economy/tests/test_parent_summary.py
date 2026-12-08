from datetime import date, datetime, timedelta
from datetime import timezone as utc
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from economy import campaigns, missions
from economy.models import (
    Achievement,
    AchievementAward,
    CampaignEdition,
    CampaignRun,
    CampaignRunStatus,
    CaregiverProfile,
    ChapterCompletion,
    ChildProfile,
    FamilySettings,
    MissionHelpRequest,
    MissionOccurrence,
    MissionStatus,
    RequestStatus,
    Reward,
    RewardRequest,
    Task,
    TaskClaim,
    TaskCompletion,
)
from economy.parent_summary import DETAIL_LIMIT, daily_activity, weekly_activity
from economy.services import approve_task_claim

ZONE = ZoneInfo("America/Sao_Paulo")
DAY = date(2026, 12, 7)
NOW = datetime(2026, 12, 7, 16, tzinfo=utc.utc)
START = datetime(2026, 12, 7, 3, tzinfo=utc.utc)
END = datetime(2026, 12, 8, 3, tzinfo=utc.utc)


class ParentSummaryTests(TestCase):
    def setUp(self):
        self.parent = get_user_model().objects.create_user("parent")
        self.client.force_login(self.parent)
        self.url = reverse("parent_dashboard")
        self.child = ChildProfile.objects.create(name="Lia", balance=10, theme_selected=True)
        self.sibling = ChildProfile.objects.create(name="Bia", theme_selected=True)
        self.family = FamilySettings.load()
        self.family.timezone_name = ZONE.key
        self.family.save(update_fields=["timezone_name"])

    def complete_mission(self, moment, child=None, *, task=None, approval=False, planned_day=None):
        child = child or self.child
        local_day = planned_day or moment.astimezone(ZONE).date()
        occurrence = MissionOccurrence.objects.create(
            child=child, task=task, title="Organizar mochila", coins=0, local_date=local_day,
            is_default_slot=False, requires_approval=approval,
        )
        with patch("django.utils.timezone.now", return_value=datetime.combine(local_day, START.time(), utc.utc)):
            claim = missions.submit_mission(child=child, occurrence=occurrence)
        if approval:
            with patch("django.utils.timezone.now", return_value=moment):
                approve_task_claim(claim=claim, actor=self.parent)
        else:
            MissionOccurrence.objects.filter(pk=occurrence.pk).update(completed_at=moment)
        return occurrence

    def test_day_uses_completion_and_local_midnights(self):
        task = Task.objects.create(title="Organizar mochila", reward=10)
        before = self.complete_mission(START - timedelta(microseconds=1))
        delayed = self.complete_mission(START, task=task, approval=True, planned_day=DAY - timedelta(days=1))
        repeated = self.complete_mission(NOW, task=task)
        after = self.complete_mission(END)
        TaskCompletion.objects.create(child=self.child, task=task, completed_on=DAY - timedelta(days=4))
        MissionOccurrence.objects.create(
            child=self.child, title="Sem crédito", coins=0, local_date=DAY,
            completed_at=NOW, status=MissionStatus.COMPLETED,
        )
        self.complete_mission(NOW, self.sibling)

        with patch("django.utils.timezone.now", return_value=NOW):
            response = self.client.get(self.url, {"summary-child": self.child.pk}, HTTP_ACCEPT_LANGUAGE="pt-br")
        self.assertContains(response, "Resumo diário")
        self.assertContains(response, "Prevista para 06/12/2026")
        self.assertEqual(response.context["summary_day"], DAY)
        rows = response.context["summary_rows"]
        self.assertEqual([row["child"] for row in rows], [self.child])
        self.assertEqual(rows[0]["missions"]["count"], 2)
        self.assertEqual([item.pk for item in rows[0]["missions"]["items"]], [repeated.pk, delayed.pk])
        self.assertNotIn(before.pk, [item.pk for item in rows[0]["missions"]["items"]])
        self.assertNotIn(after.pk, [item.pk for item in rows[0]["missions"]["items"]])
        self.assertEqual(self.child.occurrence_credits.count(), 4)
        self.assertFalse(self.child.achievement_awards.exists())
        self.child.refresh_from_db()
        self.assertEqual(self.child.balance, 10)

    def test_batched_counts_include_chapter_campaign_medal_and_distinct_help(self):
        occurrences = [self.complete_mission(NOW) for _ in range(DETAIL_LIMIT + 2)]
        mission = occurrences[-1]
        MissionHelpRequest.objects.create(occurrence=mission, requested_at=START, answered_at=NOW)
        MissionHelpRequest.objects.create(occurrence=mission, requested_at=NOW)
        MissionHelpRequest.objects.create(occurrence=occurrences[0], requested_at=END)
        edition = CampaignEdition.objects.get(is_builtin=True)
        run = campaigns.start_run(child=self.child, edition=edition)
        with patch("django.utils.timezone.now", return_value=NOW):
            ChapterCompletion.objects.create(run=run, chapter=edition.chapters.first())
            AchievementAward.objects.create(
                child=self.child, achievement=Achievement.objects.get(code="first-adventure"), key="0:first-adventure",
            )
        CampaignRun.objects.filter(pk=run.pk).update(status=CampaignRunStatus.FINISHED, finished_at=NOW)

        with self.assertNumQueries(5):
            rows = daily_activity([self.child, self.sibling], DAY, ZONE)
            self.assertTrue(rows[0]["chapters"]["items"][0].chapter.display_title)
            self.assertTrue(rows[0]["campaigns"]["items"][0].edition.display_title)
            self.assertTrue(rows[0]["medals"]["items"][0].achievement.display_title)
        self.assertEqual(rows[0]["missions"]["count"], DETAIL_LIMIT + 2)
        self.assertEqual(len(rows[0]["missions"]["items"]), DETAIL_LIMIT)
        self.assertEqual([rows[0][category]["count"] for category in ("chapters", "campaigns", "medals", "help")], [1, 1, 1, 1])
        self.assertTrue(all(rows[1][category]["count"] == 0 for category in ("missions", "chapters", "campaigns", "medals", "help")))

    def test_past_and_invalid_filters_keep_current_pending_requests(self):
        task = Task.objects.create(title="Tarefa legada pendente", reward=9)
        claim = TaskClaim.objects.create(child=self.child, task=task, task_title=task.title, reward_snapshot=9)
        reward = Reward.objects.create(title="Passeio", cost=10)
        RewardRequest.objects.create(child=self.child, reward=reward, reward_title=reward.title, cost_snapshot=10)
        for status in ("outstanding", "delivered", "refunded"):
            RewardRequest.objects.create(
                child=self.child, reward=reward, reward_title=reward.title, cost_snapshot=10,
                status=RequestStatus.APPROVED,
                fulfilled_at=NOW if status == "delivered" else None,
                refunded_at=NOW if status == "refunded" else None,
            )
        self.family.real_shop_enabled = False
        self.family.save(update_fields=["real_shop_enabled"])
        filters = {"summary-date": (DAY - timedelta(days=2)).isoformat(), "summary-child": self.sibling.pk}
        with patch("django.utils.timezone.now", return_value=NOW):
            response = self.client.get(self.url, filters)
            self.assertEqual(response.context["pending_count"], 2)
            self.assertEqual(response.context["deliveries_pending"], 1)
            self.assertContains(response, 'id="parent-pending-requests-fragment"')
            self.assertContains(response, "Tarefa legada pendente")
            self.assertContains(response, "#reward-deliveries")
            self.assertContains(response, "The pending requests above are current.")
            for invalid in ({"summary-child": "99999"}, {"summary-date": "invalid"}, {"summary-date": "2026-12-08"}):
                bad = self.client.get(self.url, invalid)
                self.assertTrue(bad.context["summary_form"].errors)
                self.assertIsNone(bad.context.get("summary_rows"))
                self.assertEqual(bad.context["pending_count"], 2)
        claim.refresh_from_db()
        self.assertEqual(claim.status, RequestStatus.PENDING)

    def test_caregiver_and_expired_session_do_not_get_summary(self):
        guest = get_user_model().objects.create_user("caregiver")
        caregiver = CaregiverProfile.objects.create(
            user=guest, label="Cuidador", login_code="ABCD", access_until=DAY,
        )
        caregiver.children.add(self.child)
        task = Task.objects.create(title="Pedido da criança autorizada", reward=9)
        TaskClaim.objects.create(child=self.child, task=task, task_title=task.title, reward_snapshot=9)
        self.client.force_login(guest)
        with patch("django.utils.timezone.now", return_value=NOW):
            response = self.client.get(self.url, {"summary-child": self.sibling.pk, "summary-period": "week"})
            self.assertNotContains(response, 'id="parent-daily-summary"')
            self.assertContains(response, "Pedido da criança autorizada")
        caregiver.access_until = DAY - timedelta(days=1)
        caregiver.save(update_fields=["access_until"])
        with patch("django.utils.timezone.now", return_value=NOW):
            expired = self.client.get(self.url)
        self.assertEqual(expired.status_code, 302)


    def test_week_uses_local_monday_boundary_and_includes_sunday(self):
        following_monday = START + timedelta(days=7)
        for instant in (START - timedelta(microseconds=1), START,
                        following_monday - timedelta(microseconds=1), following_monday):
            self.complete_mission(instant)
        self.complete_mission(START, self.sibling)

        with patch("django.utils.timezone.now", return_value=following_monday):
            response = self.client.get(self.url, {
                "summary-period": "week", "summary-date": "2026-12-09", "summary-child": self.child.pk,
            }, HTTP_ACCEPT_LANGUAGE="pt-BR")
        self.assertContains(response, "Resumo semanal")
        self.assertContains(response, "Segunda a domingo")
        self.assertContains(response, "Semana anterior")
        self.assertContains(response, "Próxima semana")
        self.assertContains(response, f"summary-date=2026-12-13&amp;summary-child={self.child.pk}")
        self.assertEqual(response.context["summary_monday"], DAY)
        self.assertEqual(response.context["summary_sunday"], DAY + timedelta(days=6))
        row, = response.context["summary_rows"]
        self.assertEqual(row["child"], self.child)
        self.assertEqual([day["missions"] for day in row["days"]], [1, 0, 0, 0, 0, 0, 1])
        self.assertEqual(row["totals"]["missions"], 2)

    def test_current_week_only_shows_elapsed_days_and_keeps_queue(self):
        task = Task.objects.create(title="Pendência atual", reward=9)
        TaskClaim.objects.create(child=self.sibling, task=task, task_title=task.title, reward_snapshot=9)
        self.complete_mission(NOW)
        self.complete_mission(END)

        with patch("django.utils.timezone.now", return_value=NOW):
            response = self.client.get(self.url, {"summary-period": "week", "summary-child": self.child.pk})
            invalid = self.client.get(self.url, {"summary-period": "week", "summary-child": "999999"})
        self.assertContains(response, "Activity through today")
        self.assertNotContains(response, "Next week")
        self.assertContains(response, "Pendência atual")
        self.assertEqual(response.context["pending_count"], 1)
        row, = response.context["summary_rows"]
        self.assertEqual([day["date"] for day in row["days"]], [DAY])
        self.assertEqual(row["totals"]["missions"], 1)
        self.assertTrue(invalid.context["summary_form"].errors)
        self.assertIsNone(invalid.context.get("summary_rows"))

    def test_week_reuses_daily_sources_and_deduplicates_help_in_weekly_total(self):
        mission = self.complete_mission(NOW)
        for moment in (START, NOW, END):
            MissionHelpRequest.objects.create(occurrence=mission, requested_at=moment, answered_at=moment)
        edition = CampaignEdition.objects.get(is_builtin=True)
        run = campaigns.start_run(child=self.child, edition=edition)
        with patch("django.utils.timezone.now", return_value=END):
            ChapterCompletion.objects.create(run=run, chapter=edition.chapters.first())
            AchievementAward.objects.create(
                child=self.child, achievement=Achievement.objects.get(code="first-adventure"), key="0:first-adventure",
            )
        CampaignRun.objects.filter(pk=run.pk).update(status=CampaignRunStatus.FINISHED, finished_at=END)

        tuesday = DAY + timedelta(days=1)
        with self.assertNumQueries(6):
            row, sibling = weekly_activity([self.child, self.sibling], DAY, tuesday, ZONE)
        for entry in row["days"]:
            daily, = daily_activity([self.child], entry["date"], ZONE)
            self.assertEqual(entry, {
                "date": entry["date"], **{category: daily[category]["count"] for category in row["totals"]},
            })
        self.assertEqual([day["help"] for day in row["days"]], [1, 1])
        self.assertEqual(row["totals"], {"missions": 1, "chapters": 1, "campaigns": 1, "medals": 1, "help": 1})
        self.assertEqual(sibling["totals"], dict.fromkeys(row["totals"], 0))
