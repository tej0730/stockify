from django.core.management.base import BaseCommand
from core.models import Stock
from core.utils import update_stock_data, INDIAN_STOCKS_BY_SECTOR
import time
import logging

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Updates stock data for all stocks in the database'

    def handle(self, *args, **options):
        self.stdout.write('Starting stock data update...')
        
        # Get all unique stock symbols from INDIAN_STOCKS_BY_SECTOR
        all_stocks = set()
        for sector_stocks in INDIAN_STOCKS_BY_SECTOR.values():
            all_stocks.update(sector_stocks)
        
        total = len(all_stocks)
        updated = 0
        failed = 0
        
        for i, symbol in enumerate(all_stocks, 1):
            self.stdout.write(f'Processing {symbol} ({i}/{total})...')
            
            try:
                stock = update_stock_data(symbol)
                if stock:
                    updated += 1
                    self.stdout.write(self.style.SUCCESS(f'Successfully updated {symbol}'))
                else:
                    failed += 1
                    self.stdout.write(self.style.WARNING(f'Failed to update {symbol}'))
                
                # Add a small delay to avoid hitting rate limits
                time.sleep(1)
                
            except Exception as e:
                failed += 1
                self.stdout.write(self.style.ERROR(f'Error updating {symbol}: {str(e)}'))
        
        self.stdout.write(self.style.SUCCESS(
            f'Stock update completed. Updated: {updated}, Failed: {failed}, Total: {total}'
        )) 