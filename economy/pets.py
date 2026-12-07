from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils.translation import gettext as _

from economy.models import (
    CampaignRun, CampaignRunStatus, ChapterCompanion, CharacterSlot, ChildProfile,
    CompanionPet, LevelUnlock, UnlockGrant,
)

FOX_CODE = "fox-companion"
SCARF_XP = 1
GOLD_COAT_XP = 2


def fox_for(child):
    return CompanionPet.objects.filter(grant__child=child, grant__unlock__code=FOX_CODE).select_related("grant").first()


def equipped_pet_for(child):
    return CompanionPet.objects.filter(
        grant__child=child, grant__equipped_cosmetic__child=child,
        grant__equipped_cosmetic__slot=CharacterSlot.PET,
    ).first()


def experience(pet):
    return pet.chapter_visits.filter(completion__isnull=False).count()


def visual(pet):
    if pet.gold_coat:
        name = "fox-gold-scarf" if pet.wears_scarf else "fox-gold"
    else:
        name = "fox-scarf" if pet.wears_scarf else FOX_CODE
    return f"character/kawaii-v1/{name}.webp"


def story_companion(story):
    visit = ChapterCompanion.objects.filter(
        run__child=story.child, pet__grant__child=story.child,
        run__activities__story=story, run__activities__requirement__chapter_id=F("chapter_id"),
    ).select_related("pet__grant__unlock").first()
    return visit.pet if visit else None


@transaction.atomic
def adopt_fox(child):
    child = ChildProfile.objects.select_for_update().get(pk=child.pk, is_active=True)
    unlock = LevelUnlock.objects.get(code=FOX_CODE)
    from economy.achievements import schedule_reconcile

    grant, created = UnlockGrant.objects.get_or_create(child=child, unlock=unlock)
    pet, _created = CompanionPet.objects.get_or_create(grant=grant)
    if created:
        schedule_reconcile(child.pk)
    return pet


@transaction.atomic
def customize(child, *, name, gold_coat, wears_scarf):
    pet = fox_for(child)
    if pet is None:
        raise ValidationError(_("Adopt the fox first."))
    xp = experience(pet)
    if (gold_coat and xp < GOLD_COAT_XP) or (wears_scarf and xp < SCARF_XP):
        raise ValidationError(_("This pet style is still locked."))
    pet.name = name
    pet.gold_coat = gold_coat
    pet.wears_scarf = wears_scarf
    pet.save(update_fields=["name", "gold_coat", "wears_scarf"])
    return pet


@transaction.atomic
def choose_companion(*, child, run_id, chapter_id, bring):
    from economy.campaigns import current_chapter

    run = CampaignRun.objects.select_for_update().get(pk=run_id, child=child)
    chapter = current_chapter(run)
    if run.status != CampaignRunStatus.ACTIVE or chapter is None or chapter.pk != chapter_id:
        raise ValidationError(_("Choose a pet for the active chapter."))
    visits = ChapterCompanion.objects.filter(run=run, chapter=chapter, completion__isnull=True)
    if not bring:
        visits.delete()
        return
    pet = equipped_pet_for(child)
    if pet is None:
        raise ValidationError(_("Equip an adopted pet first."))
    ChapterCompanion.objects.update_or_create(run=run, chapter=chapter, defaults={"pet": pet})


def record_chapter_completion(completion):
    ChapterCompanion.objects.filter(
        run=completion.run, chapter=completion.chapter, completion__isnull=True,
        pet__grant__child_id=completion.run.child_id,
    ).update(completion=completion)
