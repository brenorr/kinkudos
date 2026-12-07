from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from economy import pets
from economy.auth import child_required
from economy.forms import StyledFormMixin
from economy.models import CampaignRun, CharacterSlot


class PetStyleForm(StyledFormMixin, forms.Form):
    name = forms.CharField(label=gettext_lazy("Pet name"), max_length=40, required=False)
    gold_coat = forms.BooleanField(label=gettext_lazy("Golden coat"), required=False)
    wears_scarf = forms.BooleanField(label=gettext_lazy("Wear a scarf"), required=False)


@child_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def child_pet(request):
    child = request.child
    pet = pets.fox_for(child)
    xp = pets.experience(pet) if pet else 0
    initials = {"name": pet.name, "gold_coat": pet.gold_coat, "wears_scarf": pet.wears_scarf} if pet else {}
    form = PetStyleForm(initial=initials)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "adopt":
            pets.adopt_fox(child)
            messages.success(request, _("Your fox is ready to join you."))
            return redirect("child_pet")
        if pet is None:
            raise Http404
        if action == "style":
            form = PetStyleForm(request.POST)
            if form.is_valid():
                try:
                    pets.customize(child, **form.cleaned_data)
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    return redirect("child_pet")
        elif action in {"pet", "greet"}:
            response = _("Your fox wags its tail.") if action == "pet" else _("Your fox greets you with a smile.")
            messages.success(request, response)
            return redirect("child_pet")
        elif action == "celebrate" and xp:
            messages.success(request, _("Your fox celebrates your adventure together!"))
            return redirect(f"{reverse('child_pet')}?celebrate=1")
        else:
            raise Http404
    equipped = pet is not None and child.equipped_cosmetics.filter(slot=CharacterSlot.PET, grant=pet.grant).exists()
    return render(request, "economy/child_pet.html", {
        "child": child, "pet": pet, "xp": xp, "form": form, "equipped": equipped,
        "scarf_unlocked": xp >= pets.SCARF_XP, "gold_unlocked": xp >= pets.GOLD_COAT_XP,
        "already_owns_fox": pet is None and child.unlock_grants.filter(unlock__code=pets.FOX_CODE).exists(),
        "visual": pets.visual(pet) if pet else "character/kawaii-v1/fox-companion.webp",
        "celebrate": xp > 0 and request.GET.get("celebrate") == "1",
    })


@child_required
@require_POST
def child_chapter_pet(request, run_id, chapter_id):
    action = request.POST.get("action")
    if action not in {"bring", "leave"}:
        raise Http404
    try:
        pets.choose_companion(child=request.child, run_id=run_id, chapter_id=chapter_id, bring=action == "bring")
    except CampaignRun.DoesNotExist as exc:
        raise Http404 from exc
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect(f"{reverse('child_adventures')}#chapter-{run_id}-{chapter_id}")
