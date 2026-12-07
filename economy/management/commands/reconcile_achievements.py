from django.core.management.base import BaseCommand

from economy.achievements import reconcile
from economy.models import ChildProfile


class Command(BaseCommand):
    help = "Reconcile automatic medals from the existing activity history."

    def handle(self, *args, **options):
        child_ids = list(ChildProfile.objects.filter(is_active=True).values_list("pk", flat=True))
        for child_id in child_ids:
            reconcile(child_id)
        self.stdout.write(self.style.SUCCESS(f"Reconciled medals for {len(child_ids)} active profiles."))
