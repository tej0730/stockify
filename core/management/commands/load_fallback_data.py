from django.core.management.base import BaseCommand
from core.models import FallbackStockData
import yfinance as yf
from decimal import Decimal
import time
from core.utils import INDIAN_STOCKS_BY_SECTOR

class Command(BaseCommand):
    help = "Loads latest fallback data for top 100 Indian stocks"

    def get_top_100_symbols(self):
        """Get top 100 Indian stock symbols from our predefined sectors"""
        symbols = []
        for sector_stocks in INDIAN_STOCKS_BY_SECTOR.values():
            symbols.extend(list(sector_stocks.keys()))
        # Add some additional large-cap stocks if needed
        additional_symbols = [
            "ASIANPAINT", "ULTRACEMCO", "TITAN", "BAJAJFINSV", "NESTLEIND",
            "SUNPHARMA", "DIVISLAB", "POWERGRID", "NTPC", "ONGC"
        ]
        symbols.extend(additional_symbols)
        # Remove duplicates and take first 100
        return list(dict.fromkeys(symbols))[:100]

    def handle(self, *args, **options):
        symbols = [f"{sym}.NS" for sym in self.get_top_100_symbols()]
        
        # Process symbols in smaller batches to avoid rate limits
        batch_size = 2
        for i in range(0, len(symbols), batch_size):
            batch = symbols[i:i + batch_size]
            try:
                # Download data for current batch
                data = yf.download(tickers=" ".join(batch), period="1d", interval="1d")
                
                # Handle single stock response differently
                if len(batch) == 1:
                    data_dict = {
                        'Close': {batch[0]: data['Close']},
                        'High': {batch[0]: data['High']},
                        'Low': {batch[0]: data['Low']}
                    }
                else:
                    data_dict = data

                for symbol in batch:
                    sym = symbol.replace(".NS", "")
                    try:
                        # Get the last valid price for each metric
                        close_series = data_dict['Close'][symbol].dropna()
                        high_series = data_dict['High'][symbol].dropna()
                        low_series = data_dict['Low'][symbol].dropna()
                        
                        if not close_series.empty:
                            close_price = Decimal(str(close_series.iloc[-1]))
                            high = Decimal(str(high_series.iloc[-1]))
                            low = Decimal(str(low_series.iloc[-1]))

                            # Get additional info using Ticker
                            ticker = yf.Ticker(symbol)
                            info = ticker.info
                            market_cap = info.get('marketCap', None)
                            pe_ratio = info.get('trailingPE', None)
                            name = info.get('longName', sym)

                            # Convert market_cap to crores (1 crore = 10 million)
                            if market_cap:
                                market_cap = int(market_cap / 10000000)  # Convert to crores

                            FallbackStockData.objects.update_or_create(
                                symbol=sym,
                                defaults={
                                    'name': name,
                                    'last_price': close_price,
                                    'day_high': high,
                                    'day_low': low,
                                    'market_cap': market_cap,
                                    'pe_ratio': Decimal(str(pe_ratio)) if pe_ratio else None
                                }
                            )
                            self.stdout.write(self.style.SUCCESS(f"Updated: {sym}"))

                    except Exception as e:
                        self.stderr.write(f"Error updating {sym}: {str(e)}")
                
                # Wait between batches to avoid rate limits
                if i + batch_size < len(symbols):
                    time.sleep(2)
                    
            except Exception as e:
                self.stderr.write(f"Batch download failed: {str(e)}")
                time.sleep(5)  # Wait longer after a failure