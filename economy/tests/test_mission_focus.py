from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from economy import guardians
from economy.models import ChildProfile, MissionOccurrence, MissionStatus, RequestStatus, Task
from economy.services import approve_task_claim


class MissionFocusTests(TestCase):
    def setUp(self):
        self.child = ChildProfile.objects.create(name="Lia", theme_selected=True)
        self.parent = get_user_model().objects.create_user("guardian")
        self.sign_in(self.child)
        self.task = Task.objects.create(
            title="Arrumar mochila", reward=6, xp_reward=11,
            checklist=["Guardar o estojo", "Fechar a mochila"],
            instructions="Comece pela mesa.", timer_minutes=4,
        )

    def sign_in(self, child):
        session = self.client.session
        session["child_id"] = child.pk
        session.save()

    def start(self):
        result = self.client.post(reverse("child_start_mission", args=[self.task.pk]))
        self.occurrence = self.child.missions.get()
        self.mission_url = reverse("child_mission", args=[self.occurrence.pk])
        self.action_url = reverse("child_mission_action", args=[self.occurrence.pk])
        self.focus_url = self.mission_url + "?view=focus"
        self.assertRedirects(result, self.mission_url, fetch_redirect_response=False)

    def mark(self, step, checked="1"):
        return self.client.post(self.action_url, {"action": "step", "view": "focus", "step": step, "checked": checked})

    def test_reading_controls_target_only_instructions_and_the_current_step(self):
        self.start()
        overview = self.client.get(self.mission_url, HTTP_ACCEPT_LANGUAGE="pt-br")
        self.assertContains(overview, 'data-read-aloud="mission-instructions"')
        self.assertContains(overview, "Ouvir instruções")
        self.assertNotContains(overview, 'data-read-aloud="mission-step-text"')

        focus = self.client.get(self.focus_url, HTTP_ACCEPT_LANGUAGE="pt-br")
        self.assertContains(focus, 'data-read-aloud="mission-step-text"')
        self.assertContains(focus, 'aria-controls="mission-step-text"')
        self.assertContains(focus, "Ouvir esta etapa")
        self.assertContains(focus, "Parar leitura")
        self.assertContains(focus, "Nenhuma voz local disponível neste idioma.")
        self.assertContains(focus, "Guardar o estojo")
        self.assertNotContains(focus, "Fechar a mochila")

    def test_today_focus_and_explicit_steps_reuse_saved_checklist(self):
        self.start()
        dashboard = self.client.get(reverse("child_dashboard"))
        self.assertContains(dashboard, self.focus_url)
        self.assertContains(dashboard, 'id="hoje"')
        home = dashboard.content.decode()
        self.assertLess(home.index('id="hoje"'), home.index('id="darbai"'))
        self.assertLess(home.index('id="darbai"'), home.index('class="panel child-rpg-links"'))

        initial = self.client.get(self.focus_url, HTTP_ACCEPT_LANGUAGE="pt-br")
        self.assertContains(initial, "Etapa 1 de 2")
        self.assertContains(initial, "Guardar o estojo")
        self.assertNotContains(initial, "Fechar a mochila")
        self.assertContains(initial, 'data-mission-timer="4"')
        self.assertNotContains(initial, 'value="submit"')
        self.assertRedirects(self.mark(1), self.focus_url, fetch_redirect_response=False)
        next_step = self.client.get(self.focus_url)
        self.assertContains(next_step, "Step 2 of 2")
        self.assertContains(next_step, "Fechar a mochila")

        self.mark(2)
        self.mark(1)  # replay an older step submission
        self.occurrence.refresh_from_db()
        self.assertEqual(self.occurrence.checked_steps, [0, 1])
        self.assertContains(self.client.get(self.focus_url), 'value="submit"')
        self.assertRedirects(self.mark(1, "0"), self.focus_url + "&step=1", fetch_redirect_response=False)
        self.occurrence.refresh_from_db()
        self.assertEqual(self.occurrence.checked_steps, [1])
        self.assertContains(self.client.get(self.mission_url), "Fechar a mochila")
        self.assertFalse(self.child.occurrence_credits.exists())

    def test_help_stays_on_step_and_keeps_the_existing_workflow(self):
        self.start()
        data = {"action": "help", "view": "focus", "step": "2"}
        self.assertRedirects(self.client.post(self.action_url, data), self.focus_url + "&step=2",
                             fetch_redirect_response=False)
        self.client.post(self.action_url, data)
        request = self.occurrence.help_requests.get()
        guardians.answer_help(request_id=request.pk, child=self.child, actor=self.parent, text="Veja na mesa.")
        focus = self.client.get(self.focus_url + "&step=2")
        self.assertContains(focus, "Veja na mesa.")
        self.assertContains(focus, "Ask for help again")
        self.occurrence.refresh_from_db()
        self.assertEqual(self.occurrence.status, MissionStatus.IN_PROGRESS)
        self.assertEqual(self.occurrence.checked_steps, [])

    def test_submission_and_revision_return_to_focus_and_credit_once(self):
        self.start()
        submit = {"action": "submit", "view": "focus"}
        self.assertRedirects(self.client.post(self.action_url, submit), self.focus_url, fetch_redirect_response=False)
        self.assertFalse(self.child.task_claims.exists())
        self.mark(1)
        self.mark(2)
        self.client.post(self.action_url, submit)
        self.client.post(self.action_url, submit)
        claim = self.child.task_claims.get()
        self.assertEqual(claim.status, RequestStatus.PENDING)
        self.assertFalse(self.child.occurrence_credits.exists())

        self.client.force_login(self.parent)
        self.client.post(reverse("parent_decide_task", args=[claim.pk, "revise"]), {"reason": "Confira o estojo."})
        self.client.logout()
        self.sign_in(self.child)
        self.assertContains(self.client.get(self.focus_url), "Confira o estojo.")
        correction_url = reverse("child_resubmit_task", args=[claim.pk])
        self.assertRedirects(self.client.post(correction_url, {"view": "focus"}), self.focus_url,
                             fetch_redirect_response=False)
        entry = approve_task_claim(claim=claim, actor=self.parent)
        self.assertEqual(approve_task_claim(claim=claim, actor=self.parent).pk, entry.pk)
        self.assertEqual(self.child.occurrence_credits.get().xp, 11)
        self.assertContains(self.client.get(self.focus_url), "Mission complete.")

    def test_instruction_only_mission_and_access_rules(self):
        self.task.checklist = []
        self.task.timer_minutes = None
        self.task.requires_approval = False
        self.task.save()
        self.start()
        page = self.client.get(self.focus_url)
        self.assertContains(page, "Comece pela mesa.")
        self.assertContains(page, "Complete mission")
        self.assertNotContains(page, "data-mission-timer")
        self.assertRedirects(self.client.post(self.action_url, {"action": "submit", "view": "focus"}),
                             self.focus_url, fetch_redirect_response=False)
        self.assertEqual(self.child.occurrence_credits.count(), 1)
        sibling = ChildProfile.objects.create(name="Bia", theme_selected=True)
        self.sign_in(sibling)
        self.assertEqual(self.client.get(self.focus_url).status_code, 404)
        self.assertEqual(self.mark(1).status_code, 404)

    def test_focus_does_not_unlock_expired_or_out_of_range_steps(self):
        self.start()
        self.assertContains(self.client.get(self.focus_url + "&step=999"), "Step 1 of 2")
        self.mark(999)
        MissionOccurrence.objects.filter(pk=self.occurrence.pk).update(deadline=timezone.now() - timedelta(minutes=2))
        self.mark(1)
        page = self.client.get(self.focus_url)
        self.assertContains(page, "outside its scheduled time")
        self.assertNotContains(page, "Mark step complete")
        self.occurrence.refresh_from_db()
        self.assertEqual(self.occurrence.checked_steps, [])
