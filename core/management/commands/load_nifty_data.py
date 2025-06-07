from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import Stock
import requests
from decimal import Decimal
import time
import json

class Command(BaseCommand):
    help = 'Scrape Nifty 50 stock data from NSE website'

    def handle(self, *args, **options):
        # Headers to mimic a real browser
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': '*/*',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Referer': 'https://www.nseindia.com/market-data/live-equity-market',
            'sec-ch-ua': '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin'
        }

        try:
            # Create a session to maintain cookies
            session = requests.Session()
            
            # First visit the homepage to get cookies
            self.stdout.write('Initializing session with NSE...')
            home_url = 'https://www.nseindia.com/'
            home_response = session.get(home_url, headers=headers, timeout=10)
            if home_response.status_code != 200:
                self.stdout.write(f'Error: Failed to initialize session. Status code: {home_response.status_code}')
                return
            time.sleep(2)  # Wait for cookies to be set
            
            # Visit the market data page to set additional cookies
            market_url = 'https://www.nseindia.com/market-data/live-equity-market'
            market_response = session.get(market_url, headers=headers, timeout=10)
            if market_response.status_code != 200:
                self.stdout.write(f'Error: Failed to access market data page. Status code: {market_response.status_code}')
                return
            time.sleep(2)
            
            # Now fetch the Nifty 50 list
            self.stdout.write('Fetching Nifty 50 data...')
            nifty_url = 'https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%2050'
            response = session.get(nifty_url, headers=headers, timeout=10)
            
            # Check if response is valid
            if response.status_code != 200:
                self.stdout.write(f'Error: NSE returned status code {response.status_code}')
                return
            
            # Try to parse JSON response
            try:
                # requests automatically handles gzip decompression
                data = response.json()
            except json.JSONDecodeError as e:
                self.stdout.write(f'Error: Invalid JSON response from NSE:\nStatus Code: {response.status_code}\nHeaders: {response.headers}\nResponse Text: {response.text[:200]}')
                return
            
            if 'data' not in data:
                self.stdout.write('Error: Unexpected response format from NSE')
                return
            
            # Process each stock
            for stock in data['data']:
                try:
                    symbol = stock['symbol']
                    self.stdout.write(f'Processing {symbol}...')
                    
                    # Get detailed stock info
                    time.sleep(1)  # Rate limiting
                    stock_url = f'https://www.nseindia.com/api/quote-equity?symbol={symbol}'
                    stock_response = session.get(stock_url, headers=headers, timeout=10)
                    
                    if stock_response.status_code != 200:
                        self.stdout.write(f'Error fetching details for {symbol}: Status code {stock_response.status_code}')
                        continue
                    
                    try:
                        stock_data = stock_response.json()
                    except json.JSONDecodeError as e:
                        self.stdout.write(f'Error parsing JSON for {symbol}: {str(e)}')
                        continue
                    
                    # Update or create stock in database
                    stock_obj, created = Stock.objects.update_or_create(
                        symbol=symbol,
                        defaults={
                            'name': stock['symbol'],
                            'current_price': Decimal(str(stock['lastPrice'])),
                            'day_high': Decimal(str(stock['dayHigh'])),
                            'day_low': Decimal(str(stock['dayLow'])),
                            'volume': int(stock['totalTradedVolume']),
                            'market_cap': Decimal(str(stock['marketCap'])) if 'marketCap' in stock else 0,
                            'pe_ratio': Decimal(str(stock['pe'])) if 'pe' in stock else 0,
                            'sector': stock.get('industry', 'Unknown'),
                            'is_live': False,
                            'last_updated': timezone.now()
                        }
                    )
                    
                    self.stdout.write(f'Successfully updated {symbol}')
                    
                except Exception as e:
                    self.stdout.write(f'Error processing {symbol}: {str(e)}')
                    continue
                    
        except Exception as e:
            self.stdout.write(f'Error: {str(e)}')