from django.core.management.base import BaseCommand

from EmployerApp.care_coins import process_expired_unlocks


class Command(BaseCommand):
    help = 'Refund 1 Care Coin for unlocked caregivers who did not reply within 24 hours.'

    def handle(self, *args, **options):
        count = process_expired_unlocks()
        self.stdout.write(self.style.SUCCESS(f'Processed {count} expired Care Coin unlock(s).'))
