from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from economy import campaigns, guardians, inventory, missions, pets, shops
from economy.models import (
    CampaignEdition, ChapterCompanion, ChildProfile, LedgerKind, LevelUnlock, MissionOccurrence,
    StoryMode, VirtualOffer,
)
from economy.services import post_ledger_entry


class CompanionTests(TestCase):
    def setUp(self):
        self.child = ChildProfile.objects.create(name="Lia", balance=100, theme_selected=True)
        self.guardian = get_user_model().objects.create_user("guardian")
        self.fox = LevelUnlock.objects.get(code=pets.FOX_CODE)
        self.pet_url = reverse("child_pet")
        session = self.client.session
        session["child_id"] = self.child.pk
        session.save()

    def test_free_adoption_and_interactions(self):
        offer = VirtualOffer.objects.get(unlock=self.fox)
        self.assertFalse(offer.is_active)
        offer.is_active = True
        offer.save(update_fields=["is_active"])
        with self.assertRaisesMessage(ValidationError, "not available to buy"):
            shops.purchase_cosmetic(child=self.child, offer=offer, token=uuid4(), confirmed_price=offer.cost)
        for _ in range(2):
            self.assertRedirects(self.client.post(self.pet_url, {"action": "adopt"}), self.pet_url)
        pet = pets.fox_for(self.child)
        self.assertEqual(self.child.unlock_grants.filter(unlock=self.fox).count(), 1)
        self.assertFalse(self.child.equipped_cosmetics.exists())
        self.client.post(self.pet_url, {"action": "style", "name": "Pipoca"})
        self.assertContains(self.client.get(self.pet_url), "Pipoca")
        self.assertContains(self.client.post(self.pet_url, {"action": "pet"}, follow=True), "wags its tail")
        self.assertContains(self.client.post(self.pet_url, {"action": "greet"}, follow=True), "greets you")
        self.assertContains(self.client.post(self.pet_url, {"action": "style", "gold_coat": "on"}), "still locked")
        pet.refresh_from_db()
        self.assertFalse(pet.gold_coat)
        self.assertEqual(pets.experience(pet), 0)
        self.assertFalse(self.child.ledger_entries.exists())
        self.assertFalse(self.child.occurrence_credits.exists())

    def test_existing_purchase_and_equipment_are_reused(self):
        entry = post_ledger_entry(child=self.child, delta=-60, kind=LedgerKind.COSMETIC_PURCHASE, description="Fox")
        grant = self.child.unlock_grants.create(unlock=self.fox, purchase_entry=entry)
        inventory.set_equipment(child=self.child, grant_id=grant.pk, equip=True)
        self.assertContains(self.client.get(reverse("child_character")), "fox-companion.webp")
        pet = pets.adopt_fox(self.child)
        self.assertEqual(pet.grant, grant)
        self.assertEqual(pet.grant.purchase_entry, entry)
        self.assertEqual(self.child.equipped_cosmetics.get().grant, grant)
        self.assertEqual(self.child.ledger_entries.count(), 1)

    def test_chapter_experience_survives_pause_and_credits_once(self):
        pet = pets.adopt_fox(self.child)
        inventory.set_equipment(child=self.child, grant_id=pet.grant_id, equip=True)
        edition = CampaignEdition.objects.get(is_builtin=True)
        run = campaigns.start_run(child=self.child, edition=edition)
        chapter, bridge = edition.chapters.all()
        first_url = reverse("child_chapter_pet", args=[run.pk, chapter.pk])
        self.client.post(first_url, {"action": "bring"})
        self.client.post(first_url, {"action": "bring"})
        self.assertEqual(ChapterCompanion.objects.count(), 1)
        mission = MissionOccurrence.objects.create(
            child=self.child, title="Mochila", local_date=timezone.localdate(), coins=7, xp=9,
            requires_approval=False,
        )
        campaigns.link_activity(child=self.child, run_id=run.pk, requirement_id=chapter.requirements.get().pk, source_id=mission.pk)
        campaigns.change_run(run_id=run.pk, child=self.child, action="pause")
        with self.captureOnCommitCallbacks(execute=True):
            missions.submit_mission(child=self.child, occurrence=mission)
        self.assertEqual(pets.experience(pet), 0)
        campaigns.change_run(run_id=run.pk, child=self.child, action="resume")
        campaigns.reconcile(run.pk)
        self.assertEqual(pets.experience(pet), 1)
        pets.customize(self.child, name="Pipoca", gold_coat=False, wears_scarf=True)
        self.assertContains(self.client.get(reverse("child_character")), "fox-scarf.webp")

        story = guardians.start_story(child=self.child, narrator=self.guardian, mode=StoryMode.PREPARED)
        campaigns.link_activity(child=self.child, run_id=run.pk, requirement_id=bridge.requirements.get().pk, source_id=story.pk)
        self.client.post(reverse("child_chapter_pet", args=[run.pk, bridge.pk]), {"action": "bring"})
        inventory.set_equipment(child=self.child, grant_id=pet.grant_id, equip=False)
        self.assertContains(self.client.get(reverse("child_story", args=[story.pk])), "Pipoca")
        with self.captureOnCommitCallbacks(execute=True):
            guardians.change_story(session_id=story.pk, actor_scope={"narrator": self.guardian}, action="finish",
                                   version=1, data={"summary": "", "praise": ""})
        campaigns.reconcile(run.pk)
        self.assertEqual(pets.experience(pet), 2)
        pets.customize(self.child, name="Pipoca", gold_coat=True, wears_scarf=True)
        self.assertContains(self.client.get(self.pet_url), "fox-gold-scarf.webp")
        self.assertContains(self.client.post(self.pet_url, {"action": "celebrate"}, follow=True), "pet-celebration")
        self.assertEqual(self.child.occurrence_credits.get().xp, 9)
        self.assertEqual(self.child.ledger_entries.get().delta, 7)
        for name in ("fox-scarf", "fox-gold", "fox-gold-scarf"):
            self.assertIsNotNone(finders.find(f"character/kawaii-v1/{name}.webp"))

    def test_another_child_cannot_select_a_companion(self):
        edition = CampaignEdition.objects.get(is_builtin=True)
        run = campaigns.start_run(child=self.child, edition=edition)
        other = ChildProfile.objects.create(name="Bia", theme_selected=True)
        device = Client()
        session = device.session
        session["child_id"] = other.pk
        session.save()
        first = edition.chapters.first()
        self.assertEqual(device.post(reverse("child_chapter_pet", args=[run.pk, first.pk]), {"action": "bring"}).status_code, 404)
