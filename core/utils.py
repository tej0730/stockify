import yfinance as yf
from django.core.cache import cache
from django.conf import settings
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import get_close_matches
from decimal import Decimal
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import seaborn as sns
import io
import base64
from .models import FallbackStockData

logger = logging.getLogger(__name__)

# Common Indian stock suffixes
STOCK_SUFFIXES = [
    '.NS',  # NSE
    '.BO',  # BSE
    '-EQ',  # BSE Equity
    ''      # No suffix
]

# Common stock name patterns
COMMON_PREFIXES = [
    'TATA', 'RELIANCE', 'HDFC', 'ICICI', 'SBI', 'AXIS', 'BHARTI', 'ADANI',
    'INFOSYS', 'TCS', 'WIPRO', 'HCL', 'L&T', 'ITC', 'HINDUSTAN', 'MARUTI'
]

# Define sectors for categorization
SECTORS = {
    'BANKING': ['BANK', 'FINANCIAL', 'FINANCE', 'HOUSING'],
    'IT': ['SOFTWARE', 'TECHNOLOGY', 'TECH', 'DIGITAL'],
    'AUTO': ['MOTORS', 'AUTOMOBILE', 'AUTO', 'TYRE'],
    'PHARMA': ['PHARMA', 'HEALTHCARE', 'HOSPITAL', 'MEDICAL'],
    'ENERGY': ['POWER', 'ENERGY', 'OIL', 'GAS', 'PETRO'],
    'FMCG': ['CONSUMER', 'FMCG', 'FOOD', 'BEVERAGE'],
    'METAL': ['STEEL', 'METAL', 'MINING', 'MINERAL'],
    'TELECOM': ['TELECOM', 'COMMUNICATION'],
    'REALTY': ['REALTY', 'REAL ESTATE', 'CONSTRUCTION'],
}

# Organized Indian stocks by sector
INDIAN_STOCKS_BY_SECTOR = {
    'Tata Group': {
        'TATAMOTORS': 'Tata Motors Ltd.',
        'TATASTEEL': 'Tata Steel Ltd.',
        'TCS': 'Tata Consultancy Services Ltd.',
        'TATAPOWER': 'Tata Power Company Ltd.',
        'TATACONSUM': 'Tata Consumer Products Ltd.',
        'TATACHEM': 'Tata Chemicals Ltd.',
        'TATAELXSI': 'Tata Elxsi Ltd.',
    },
    'Reliance Group': {
        'RELIANCE': 'Reliance Industries Ltd.',
        'RCOM': 'Reliance Communications Ltd.',
        'RELINFRA': 'Reliance Infrastructure Ltd.',
    },
    'Banking & Financial': {
        'HDFCBANK': 'HDFC Bank Ltd.',
        'ICICIBANK': 'ICICI Bank Ltd.',
        'SBIN': 'State Bank of India',
        'AXISBANK': 'Axis Bank Ltd.',
        'KOTAKBANK': 'Kotak Mahindra Bank Ltd.',
        'BAJFINANCE': 'Bajaj Finance Ltd.',
        'HDFCLIFE': 'HDFC Life Insurance Company Ltd.',
    },
    'IT Companies': {
        'INFY': 'Infosys Ltd.',
        'WIPRO': 'Wipro Ltd.',
        'TECHM': 'Tech Mahindra Ltd.',
        'HCLTECH': 'HCL Technologies Ltd.',
    },
    'Telecom': {
        'BHARTIARTL': 'Bharti Airtel Ltd.',
        'IDEA': 'Vodafone Idea Ltd.',
    },
    'FMCG': {
        'HINDUNILVR': 'Hindustan Unilever Ltd.',
        'ITC': 'ITC Ltd.',
        'DABUR': 'Dabur India Ltd.',
        'MARICO': 'Marico Ltd.',
    },
    'Auto': {
        'MARUTI': 'Maruti Suzuki India Ltd.',
        'M&M': 'Mahindra & Mahindra Ltd.',
        'HEROMOTOCO': 'Hero MotoCorp Ltd.',
        'BAJAJ-AUTO': 'Bajaj Auto Ltd.',
    },
    'New Age Companies': {
        'ZOMATO': 'Zomato Ltd.',
        'NYKAA': 'FSN E-Commerce (Nykaa)',
        'PAYTM': 'One 97 Communications Ltd.',
    },
    'Others': {
        'ASIANPAINT': 'Asian Paints Ltd.',
        'ADANIENT': 'Adani Enterprises Ltd.',
    }
}

def get_sector_from_name(company_name):
    """Helper function to determine sector from company name"""
    company_name = company_name.upper()
    for sector, keywords in SECTORS.items():
        if any(keyword in company_name for keyword in keywords):
            return sector
    return 'OTHERS'

def get_cached_stock_info(symbol):
    """
    Get stock info from cache or yfinance API with caching
    """
    cache_key = f"stock_info_{symbol}"
    stock_info = cache.get(cache_key)
    
    if stock_info is None:
        try:
            ticker = yf.Ticker(symbol)
            stock_info = ticker.info
            if stock_info and 'regularMarketPrice' in stock_info:
                # Cache for CACHE_TTL seconds
                cache.set(cache_key, stock_info, settings.CACHE_TTL)
            else:
                return None
        except Exception as e:
            logger.error(f"Error fetching stock info for {symbol}: {str(e)}")
            return None
    
    return stock_info

def is_valid_stock(symbol):
    """
    Check if a stock symbol is valid using yfinance
    Tries both NSE and BSE
    """
    # Try NSE first
    if get_cached_stock_info(f"{symbol}.NS"):
        return True
    # Try BSE if NSE fails
    return bool(get_cached_stock_info(f"{symbol}.BO"))

def market_cap_in_crores(market_cap):
    """Convert a market cap in rupees to crores"""
    return market_cap / 10000000 if market_cap else None

def format_market_cap(market_cap):
    """Format market cap in Indian currency format"""
    if not market_cap:
        return "N/A"
    
    crore = market_cap / 10000000  # Convert to crores
    if crore >= 100000:
        return f"₹{crore/100000:.2f}L Cr"
    return f"₹{crore:.2f} Cr"

def format_large_number(number):
    """Format large numbers in Indian format"""
    if not number:
        return "0"
    if number >= 10000000:
        return f"{number/10000000:.2f} Cr"
    if number >= 100000:
        return f"{number/100000:.2f} L"
    return f"{number:,.0f}"

def calculate_financial_ratios(stock_info):
    """Calculate additional financial ratios"""
    try:
        return {
            'pe_ratio': stock_info.get('trailingPE', 0),
            'pb_ratio': stock_info.get('priceToBook', 0),
            'debt_to_equity': stock_info.get('debtToEquity', 0),
            'profit_margin': stock_info.get('profitMargins', 0) * 100 if stock_info.get('profitMargins') else 0,
            'dividend_yield': stock_info.get('dividendYield', 0) * 100 if stock_info.get('dividendYield') else 0,
            'roe': stock_info.get('returnOnEquity', 0) * 100 if stock_info.get('returnOnEquity') else 0,
        }
    except Exception:
        return {}

def get_stock_data_with_fallback(symbol):
    """
    Get stock data with automatic fallback to stored data.
    Returns tuple (data, is_live)
    """
    # Remove any exchange suffix
    clean_symbol = symbol.replace('.NS', '').replace('.BO', '')
    
    try:
        # Try yfinance first
        ticker = yf.Ticker(f"{clean_symbol}.NS")
        info = ticker.info
        
        if info and 'regularMarketPrice' in info:
            return {
                'symbol': clean_symbol,
                'name': info.get('longName', clean_symbol),
                'current_price': Decimal(str(info.get('regularMarketPrice', 0))),
                'day_high': Decimal(str(info.get('dayHigh', 0))),
                'day_low': Decimal(str(info.get('dayLow', 0))),
                'market_cap': info.get('marketCap'),
                'pe_ratio': info.get('trailingPE'),
                'change_percent': info.get('regularMarketChangePercent', 0),
                'volume': info.get('volume', 0)
            }, True
    except Exception as e:
        logger.warning(f"YFinance API error for {symbol}: {str(e)}")
    
    # Fallback to stored data
    try:
        fallback = FallbackStockData.objects.get(symbol=clean_symbol)
        return {
            'symbol': clean_symbol,
            'name': fallback.name,
            'current_price': fallback.last_price,
            'day_high': fallback.day_high,
            'day_low': fallback.day_low,
            'market_cap': fallback.market_cap * 10000000 if fallback.market_cap else None,  # stored in crores
            'pe_ratio': fallback.pe_ratio,
            'change_percent': 0,  # We don't store this in fallback
            'volume': 0  # We don't store this in fallback
        }, False
    except FallbackStockData.DoesNotExist:
        logger.error(f"No fallback data found for {symbol}")
        return None, False

def fetch_stock_info(symbol):
    """Enhanced helper function to fetch comprehensive stock info with fallback"""
    data, is_live = get_stock_data_with_fallback(symbol)
    
    if not data:
        return None
        
    # Add additional calculated fields
    sector = get_sector_from_name(data['name'])
    ratios = calculate_financial_ratios(data) if is_live else {}
    
    result = {
        'symbol': data['symbol'],
        'name': data['name'],
        'current_price': data['current_price'],
        'day_high': data['day_high'],
        'day_low': data['day_low'],
        'market_cap': data['market_cap'],
        'pe_ratio': data['pe_ratio'],
        'change_percent': data['change_percent'],
        'volume': data['volume'],
        'sector': sector,
        'is_live': is_live,
        **ratios
    }
    
    return result

def search_stocks(query, filters=None):
    """
    Enhanced search for stocks with filtering options
    """
    try:
        query = query.upper().strip()
        if len(query) < 2:
            return []

        results = []
        searched_symbols = set()

        # 1. Direct symbol search with NSE suffix
        symbol_with_ns = f"{query}.NS"
        stock_data = fetch_stock_info(symbol_with_ns)
        if stock_data:
            results.append(stock_data)
            searched_symbols.add(query)

        # 2. Try BSE if no NSE result
        if not results:
            symbol_with_bo = f"{query}.BO"
            stock_data = fetch_stock_info(symbol_with_bo)
            if stock_data:
                results.append(stock_data)
                searched_symbols.add(query)

        # 3. Search in predefined Indian stocks
        if len(results) < 5:
            for sector, stocks in INDIAN_STOCKS_BY_SECTOR.items():
                if len(results) >= 5:
                    break
                for symbol, name in stocks.items():
                    if symbol not in searched_symbols and (
                        query in symbol or 
                        query.lower() in name.lower()
                    ):
                        stock_data = fetch_stock_info(f"{symbol}.NS")
                        if stock_data:
                            results.append(stock_data)
                            searched_symbols.add(symbol)

        # 4. Try common variations for partial matches
        if len(results) < 5:
            for sector, stocks in INDIAN_STOCKS_BY_SECTOR.items():
                if len(results) >= 5:
                    break
                for symbol, name in stocks.items():
                    if symbol not in searched_symbols and (
                        symbol.startswith(query) or 
                        name.upper().startswith(query)
                    ):
                        stock_data = fetch_stock_info(f"{symbol}.NS")
                        if stock_data:
                            results.append(stock_data)
                            searched_symbols.add(symbol)

        # Apply filters if provided
        if filters:
            results = filter_results(results, filters)

        # Sort results
        sort_by = filters.get('sort_by', 'market_cap') if filters else 'market_cap'
        sort_order = filters.get('sort_order', 'desc') if filters else 'desc'
        
        results.sort(
            key=lambda x: (x.get(sort_by, 0) or 0),
            reverse=(sort_order == 'desc')
        )

        return results[:5]

    except Exception as e:
        logger.error(f"Error searching stocks: {str(e)}")
        return []

def filter_results(results, filters):
    """Apply filters to search results"""
    filtered = results.copy()
    
    if filters.get('sector'):
        filtered = [r for r in filtered if r['sector'] == filters['sector']]
    
    if filters.get('min_market_cap'):
        min_cap = float(filters['min_market_cap']) * 10000000  # Convert crores to absolute
        filtered = [r for r in filtered if r['market_cap'] >= min_cap]
    
    if filters.get('max_pe'):
        filtered = [r for r in filtered if r['pe_ratio'] <= float(filters['max_pe'])]
    
    if filters.get('min_price'):
        filtered = [r for r in filtered if r['price'] >= float(filters['min_price'])]
    
    if filters.get('max_price'):
        filtered = [r for r in filtered if r['price'] <= float(filters['max_price'])]
    
    if filters.get('exchange'):
        filtered = [r for r in filtered if r['exchange'] == filters['exchange']]
    
    return filtered

# Example searches
def get_example_searches():
    """Return example searches with descriptions"""
    return [
        {
            'query': 'TATA',
            'description': 'Find all TATA group companies',
            'filters': None
        },
        {
            'query': 'BANK',
            'description': 'Search banking sector stocks',
            'filters': {'sector': 'BANKING'}
        },
        {
            'query': 'IT',
            'description': 'Top IT companies by market cap',
            'filters': {
                'sector': 'IT',
                'sort_by': 'market_cap',
                'sort_order': 'desc'
            }
        },
        {
            'query': 'DIVIDEND',
            'description': 'High dividend yield stocks',
            'filters': {
                'sort_by': 'dividend_yield',
                'sort_order': 'desc'
            }
        }
    ]

def update_stock_data(symbol, max_records_per_stock=10):
    """
    Update or create stock data in the database for a given symbol.
    Returns the updated/created Stock object or None if failed.
    """
    from .models import Stock
    from decimal import Decimal
    from django.db.models import Count
    from django.db import transaction

    try:
        # Try NSE first
        stock_info = get_cached_stock_info(f"{symbol}.NS")
        if not stock_info:
            # Try BSE if NSE fails
            stock_info = get_cached_stock_info(f"{symbol}.BO")
        
        if stock_info:
            # Calculate financial ratios
            ratios = calculate_financial_ratios(stock_info)
            
            with transaction.atomic():
                # Create new stock record
                stock = Stock.objects.create(
                    symbol=symbol,
                    name=stock_info.get('longName', ''),
                    sector=stock_info.get('sector', get_sector_from_name(stock_info.get('longName', ''))),
                    current_price=Decimal(str(stock_info.get('regularMarketPrice', 0))).quantize(Decimal('0.01')),
                    day_high=Decimal(str(stock_info.get('dayHigh', 0))).quantize(Decimal('0.01')),
                    day_low=Decimal(str(stock_info.get('dayLow', 0))).quantize(Decimal('0.01')),
                    volume=stock_info.get('volume', 0),
                    market_cap=Decimal(str(stock_info.get('marketCap', 0))).quantize(Decimal('0.01')),
                    pe_ratio=Decimal(str(ratios.get('pe_ratio', 0))).quantize(Decimal('0.01')),
                    eps=Decimal(str(stock_info.get('trailingEps', 0))).quantize(Decimal('0.01')),
                    dividend_yield=Decimal(str(ratios.get('dividend_yield', 0))).quantize(Decimal('0.01'))
                )

                # Cleanup old records if we have more than max_records_per_stock
                old_records = Stock.objects.filter(symbol=symbol).order_by('-last_updated')[max_records_per_stock:]
                if old_records.exists():
                    old_records.delete()

            return stock
            
    except Exception as e:
        logger.error(f"Error updating stock data for {symbol}: {str(e)}")
    return None 

def analyze_seasonal_trends(symbol, years=10, plot=True):
    """
    Analyze seasonal trends for a given stock over specified number of years.
    
    Args:
        symbol (str): Stock symbol (e.g., 'TCS.NS')
        years (int): Number of years of historical data to analyze
        plot (bool): Whether to generate a plot
        
    Returns:
        dict: Contains monthly statistics and optionally a base64 encoded plot
    """
    try:
        # Calculate start date
        end_date = datetime.now()
        start_date = end_date - timedelta(days=years * 365)
        
        # Fetch historical data
        ticker = yf.Ticker(symbol)
        df = ticker.history(start=start_date, end=end_date)
        
        if df.empty:
            return {'error': 'No data available for the specified symbol'}
        
        # Extract month from index and create month column
        df['Month'] = df.index.month
        df['Year'] = df.index.year
        
        # Calculate monthly returns
        monthly_data = df.groupby(['Year', 'Month']).agg({
            'Close': 'last',
            'Open': 'first'
        }).reset_index()
        
        monthly_data['Return'] = ((monthly_data['Close'] - monthly_data['Open']) / 
                                monthly_data['Open'] * 100)
        
        # Calculate statistics for each month
        monthly_stats = []
        for month in range(1, 13):
            month_data = monthly_data[monthly_data['Month'] == month]
            total_years = len(month_data)
            positive_years = len(month_data[month_data['Return'] > 0])
            win_rate = (positive_years / total_years * 100) if total_years > 0 else 0
            
            avg_return = month_data['Return'].mean()
            
            monthly_stats.append({
                'month': datetime.strptime(str(month), "%m").strftime("%B"),
                'total_years': total_years,
                'positive_years': positive_years,
                'win_rate': round(win_rate, 2),
                'avg_return': round(avg_return, 2) if pd.notnull(avg_return) else 0
            })
        
        result = {
            'symbol': symbol,
            'years_analyzed': years,
            'monthly_stats': monthly_stats
        }
        
        if plot:
            # Create plot
            plt.figure(figsize=(12, 6))
            sns.set_style("whitegrid")
            
            # Prepare data for plotting
            months = [stat['month'] for stat in monthly_stats]
            win_rates = [stat['win_rate'] for stat in monthly_stats]
            
            # Create bar plot
            ax = sns.barplot(x=months, y=win_rates)
            
            # Customize plot
            plt.title(f'Seasonal Win Rate Analysis - {symbol}\n({years} Year Historical Data)')
            plt.xlabel('Month')
            plt.ylabel('Win Rate (%)')
            plt.xticks(rotation=45)
            
            # Add value labels on top of bars
            for i, v in enumerate(win_rates):
                ax.text(i, v + 1, f'{v:.1f}%', ha='center')
            
            # Save plot to bytes buffer
            buffer = io.BytesIO()
            plt.tight_layout()
            plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
            buffer.seek(0)
            plot_base64 = base64.b64encode(buffer.getvalue()).decode()
            plt.close()
            
            result['plot'] = plot_base64
        
        return result
        
    except Exception as e:
        logger.error(f"Error analyzing seasonal trends for {symbol}: {str(e)}")
        return {'error': str(e)} 

def calculate_technical_indicators(symbol, period='1y'):
    """
    Calculate technical indicators for a given stock
    
    Args:
        symbol (str): Stock symbol (e.g., 'TCS.NS')
        period (str): Time period for historical data (default: '1y')
        
    Returns:
        dict: Contains technical indicators and plot data
    """
    try:
        # Fetch historical data
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period)
        
        if df.empty:
            return {'error': 'No data available for the specified symbol'}
        
        # Calculate SMA
        df['SMA50'] = df['Close'].rolling(window=50).mean()
        df['SMA200'] = df['Close'].rolling(window=200).mean()
        
        # Calculate EMA
        df['EMA20'] = df['Close'].ewm(span=20, adjust=False).mean()
        
        # Calculate RSI
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['RSI'] = 100 - (100 / (1 + rs))
        
        # Calculate MACD
        exp1 = df['Close'].ewm(span=12, adjust=False).mean()
        exp2 = df['Close'].ewm(span=26, adjust=False).mean()
        df['MACD'] = exp1 - exp2
        df['Signal_Line'] = df['MACD'].ewm(span=9, adjust=False).mean()
        
        # Calculate Bollinger Bands
        df['BB_middle'] = df['Close'].rolling(window=20).mean()
        bb_std = df['Close'].rolling(window=20).std()
        df['BB_upper'] = df['BB_middle'] + (bb_std * 2)
        df['BB_lower'] = df['BB_middle'] - (bb_std * 2)
        
        # Create plots
        plots = {}
        
        # Price with SMA and EMA plot
        plt.figure(figsize=(12, 6))
        plt.plot(df.index, df['Close'], label='Price', color='blue')
        plt.plot(df.index, df['SMA50'], label='SMA 50', color='orange')
        plt.plot(df.index, df['SMA200'], label='SMA 200', color='red')
        plt.plot(df.index, df['EMA20'], label='EMA 20', color='green')
        plt.title(f'Price and Moving Averages - {symbol}')
        plt.xlabel('Date')
        plt.ylabel('Price')
        plt.legend()
        plt.grid(True)
        buffer = io.BytesIO()
        plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
        buffer.seek(0)
        plots['price_ma'] = base64.b64encode(buffer.getvalue()).decode()
        plt.close()
        
        # RSI plot
        plt.figure(figsize=(12, 4))
        plt.plot(df.index, df['RSI'], color='purple')
        plt.axhline(y=70, color='r', linestyle='--')
        plt.axhline(y=30, color='g', linestyle='--')
        plt.title(f'RSI - {symbol}')
        plt.xlabel('Date')
        plt.ylabel('RSI')
        plt.grid(True)
        buffer = io.BytesIO()
        plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
        buffer.seek(0)
        plots['rsi'] = base64.b64encode(buffer.getvalue()).decode()
        plt.close()
        
        # MACD plot
        plt.figure(figsize=(12, 4))
        plt.plot(df.index, df['MACD'], label='MACD', color='blue')
        plt.plot(df.index, df['Signal_Line'], label='Signal Line', color='orange')
        plt.title(f'MACD - {symbol}')
        plt.xlabel('Date')
        plt.ylabel('MACD')
        plt.legend()
        plt.grid(True)
        buffer = io.BytesIO()
        plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
        buffer.seek(0)
        plots['macd'] = base64.b64encode(buffer.getvalue()).decode()
        plt.close()
        
        # Bollinger Bands plot
        plt.figure(figsize=(12, 6))
        plt.plot(df.index, df['Close'], label='Price', color='blue')
        plt.plot(df.index, df['BB_upper'], label='Upper Band', color='gray', linestyle='--')
        plt.plot(df.index, df['BB_middle'], label='Middle Band', color='orange', linestyle='--')
        plt.plot(df.index, df['BB_lower'], label='Lower Band', color='gray', linestyle='--')
        plt.title(f'Bollinger Bands - {symbol}')
        plt.xlabel('Date')
        plt.ylabel('Price')
        plt.legend()
        plt.grid(True)
        buffer = io.BytesIO()
        plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
        buffer.seek(0)
        plots['bollinger'] = base64.b64encode(buffer.getvalue()).decode()
        plt.close()
        
        # Get latest values for summary
        latest = {
            'price': df['Close'].iloc[-1],
            'sma50': df['SMA50'].iloc[-1],
            'sma200': df['SMA200'].iloc[-1],
            'ema20': df['EMA20'].iloc[-1],
            'rsi': df['RSI'].iloc[-1],
            'macd': df['MACD'].iloc[-1],
            'signal_line': df['Signal_Line'].iloc[-1],
            'bb_upper': df['BB_upper'].iloc[-1],
            'bb_middle': df['BB_middle'].iloc[-1],
            'bb_lower': df['BB_lower'].iloc[-1]
        }
        
        return {
            'plots': plots,
            'latest': latest,
            'error': None
        }
        
    except Exception as e:
        logger.error(f"Error calculating technical indicators for {symbol}: {str(e)}")
        return {'error': str(e)} 

def calculate_fundamental_metrics(symbol):
    """
    Calculate fundamental analysis metrics for a given stock
    
    Args:
        symbol (str): Stock symbol (e.g., 'TCS.NS')
        
    Returns:
        dict: Contains fundamental metrics and analysis summary
    """
    try:
        # Fetch stock information
        ticker = yf.Ticker(symbol)
        info = ticker.info
        
        if not info:
            return {'error': 'No data available for the specified symbol'}
        
        # Extract fundamental metrics
        metrics = {
            'pe_ratio': info.get('trailingPE', None),
            'pb_ratio': info.get('priceToBook', None),
            'eps': info.get('trailingEps', None),
            'roe': info.get('returnOnEquity', None),
            'roa': info.get('returnOnAssets', None),
            'debt_to_equity': info.get('debtToEquity', None),
            'profit_margin': info.get('profitMargins', None),
            'dividend_yield': info.get('dividendYield', None),
            'beta': info.get('beta', None)
        }
        
        # Convert percentage values
        if metrics['roe']:
            metrics['roe'] = metrics['roe'] * 100
        if metrics['roa']:
            metrics['roa'] = metrics['roa'] * 100
        if metrics['profit_margin']:
            metrics['profit_margin'] = metrics['profit_margin'] * 100
        if metrics['dividend_yield']:
            metrics['dividend_yield'] = metrics['dividend_yield'] * 100
        
        # Generate ratings for each metric
        ratings = {}
        
        # P/E Rating
        if metrics['pe_ratio']:
            if metrics['pe_ratio'] < 15:
                ratings['pe_ratio'] = {'status': 'Strong', 'color': 'success'}
            elif metrics['pe_ratio'] < 25:
                ratings['pe_ratio'] = {'status': 'Stable', 'color': 'primary'}
            else:
                ratings['pe_ratio'] = {'status': 'High', 'color': 'warning'}
        
        # ROE Rating
        if metrics['roe']:
            if metrics['roe'] > 20:
                ratings['roe'] = {'status': 'Strong', 'color': 'success'}
            elif metrics['roe'] > 10:
                ratings['roe'] = {'status': 'Stable', 'color': 'primary'}
            else:
                ratings['roe'] = {'status': 'Low', 'color': 'warning'}
        
        # Debt/Equity Rating
        if metrics['debt_to_equity']:
            if metrics['debt_to_equity'] < 0.5:
                ratings['debt_to_equity'] = {'status': 'Strong', 'color': 'success'}
            elif metrics['debt_to_equity'] < 1:
                ratings['debt_to_equity'] = {'status': 'Stable', 'color': 'primary'}
            else:
                ratings['debt_to_equity'] = {'status': 'High', 'color': 'warning'}
        
        # Profit Margin Rating
        if metrics['profit_margin']:
            if metrics['profit_margin'] > 20:
                ratings['profit_margin'] = {'status': 'Strong', 'color': 'success'}
            elif metrics['profit_margin'] > 10:
                ratings['profit_margin'] = {'status': 'Stable', 'color': 'primary'}
            else:
                ratings['profit_margin'] = {'status': 'Low', 'color': 'warning'}
        
        # Generate summary verdict
        verdicts = []
        
        if metrics['pe_ratio'] and metrics['pe_ratio'] > 25:
            verdicts.append({
                'text': 'Possibly Overvalued',
                'explanation': 'High P/E ratio indicates the stock might be expensive relative to earnings',
                'color': 'warning'
            })
        
        if (metrics['roe'] and metrics['roe'] > 15 and 
            metrics['debt_to_equity'] and metrics['debt_to_equity'] < 1):
            verdicts.append({
                'text': 'Financially Strong',
                'explanation': 'Good return on equity with manageable debt levels',
                'color': 'success'
            })
        
        if metrics['dividend_yield'] and metrics['dividend_yield'] > 2:
            verdicts.append({
                'text': 'Good for Dividend Income',
                'explanation': f'Dividend yield of {metrics["dividend_yield"]:.2f}% is attractive for income investors',
                'color': 'success'
            })
        
        if not verdicts:
            verdicts.append({
                'text': 'Neutral Outlook',
                'explanation': 'No strong positive or negative signals in the fundamental metrics',
                'color': 'primary'
            })
        
        # Prepare comparison data for chart
        chart_data = {
            'labels': ['ROE', 'Profit Margin', 'Dividend Yield'],
            'values': [
                metrics['roe'] if metrics['roe'] else 0,
                metrics['profit_margin'] if metrics['profit_margin'] else 0,
                metrics['dividend_yield'] if metrics['dividend_yield'] else 0
            ]
        }
        
        return {
            'metrics': metrics,
            'ratings': ratings,
            'verdicts': verdicts,
            'chart_data': chart_data,
            'error': None
        }
        
    except Exception as e:
        logger.error(f"Error calculating fundamental metrics for {symbol}: {str(e)}")
        return {'error': str(e)}