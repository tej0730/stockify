from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import Stock
from datetime import timedelta
import logging

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Cleans up old stock records keeping only recent data'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=7,
            help='Number of days of data to keep (default: 7)'
        )
        parser.add_argument(
            '--records',
            type=int,
            default=10,
            help='Number of most recent records to keep per stock (default: 10)'
        )

    def handle(self, *args, **options):
        days = options['days']
        records_to_keep = options['records']
        cutoff_date = timezone.now() - timedelta(days=days)

        try:
            # Delete records older than specified days
            old_records = Stock.objects.filter(last_updated__lt=cutoff_date)
            deleted_count = old_records.count()
            old_records.delete()

            self.stdout.write(
                self.style.SUCCESS(
                    f'Successfully deleted {deleted_count} records older than {days} days'
                )
            )

        except Exception as e:
            self.stdout.write(
                self.style.ERROR(
                    f'Error cleaning up old records: {str(e)}'
                )
            ) 