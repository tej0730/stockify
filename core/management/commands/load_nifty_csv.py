from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import Stock
import csv
from decimal import Decimal
import os

class Command(BaseCommand):
    help = 'Load Nifty 50 stock data from CSV file'

    def handle(self, *args, **options):
        csv_file = os.path.join('core', 'data', 'nifty_data.csv')
        self.stdout.write('Loading Nifty 50 data from CSV...')

        try:
            with open(csv_file, 'r') as file:
                reader = csv.DictReader(file)
                updated_count = 0
                created_count = 0

                for row in reader:
                    # Skip comment lines or empty rows
                    if not row['symbol'] or row['symbol'].startswith('#'):
                        continue

                    try:
                        stock, created = Stock.objects.update_or_create(
                            symbol=row['symbol'],
                            defaults={
                                'name': row['name'],
                                'current_price': Decimal(row['current_price']),
                                'volume': int(row['volume']),
                                'market_cap': Decimal(row['market_cap']),
                                'pe_ratio': Decimal(row['pe_ratio']),
                                'day_high': Decimal(row['day_high']),
                                'day_low': Decimal(row['day_low']),
                                'sector': row['sector'],
                                'last_updated': timezone.now()
                            }
                        )

                        if created:
                            created_count += 1
                        else:
                            updated_count += 1
                            
                        self.stdout.write(f"Processed stock: {row['symbol']}")
                            
                    except (ValueError, TypeError) as e:
                        self.stdout.write(
                            self.style.WARNING(
                                f"Skipping invalid row for {row.get('symbol', 'unknown')}: {str(e)}"
                            )
                        )
                        continue

                self.stdout.write(
                    self.style.SUCCESS(
                        f'Successfully processed {created_count + updated_count} stocks '
                        f'({created_count} created, {updated_count} updated)'
                    )
                )

        except FileNotFoundError:
            self.stdout.write(
                self.style.ERROR(
                    f'Error: CSV file not found at {csv_file}'
                )
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f'Error: {str(e)}')
            )