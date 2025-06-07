from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views import View
from django.views.decorators.http import require_POST
from django.db import transaction
from decimal import Decimal
import yfinance as yf
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from .models import VirtualFunds, Portfolio, Transaction, Watchlist, FallbackStockData
from django.views.decorators.http import require_http_methods
from .utils import search_stocks, is_valid_stock, get_example_searches, SECTORS, INDIAN_STOCKS_BY_SECTOR, analyze_seasonal_trends, calculate_technical_indicators, calculate_fundamental_metrics, get_stock_data_with_fallback
from django.core.exceptions import ValidationError
from django.utils import timezone
from openpyxl import Workbook
from django.template.loader import render_to_string
import pdfkit
from django.conf import settings
import os
from django.db.models import Count
from django.db.models.functions import TruncDate

# Flatten the stocks dictionary for easy lookup
INDIAN_STOCKS = {
    symbol: name
    for sector_stocks in INDIAN_STOCKS_BY_SECTOR.values()
    for symbol, name in sector_stocks.items()
}

# Group companies mapping
COMPANY_GROUPS = {
    'tata': ['TATAMOTORS', 'TATASTEEL', 'TCS', 'TATAPOWER', 'TATACONSUM', 'TATACHEM', 'TATAELXSI'],
    'reliance': ['RELIANCE', 'RCOM', 'RELINFRA'],
    'adani': ['ADANIENT', 'ADANIPORTS', 'ADANIPOWER', 'ADANIGREEN'],
    'bajaj': ['BAJFINANCE', 'BAJAJ-AUTO', 'BAJAJFINSV'],
    'mahindra': ['M&M', 'MAHINDRA', 'MHRIL'],
}

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect('dashboard')  # 🚀 Redirects to dashboard
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, 'core/login.html')



def signup_view(request):
    if request.method == 'POST':
        username = request.POST['username']
        email = request.POST['email']
        password = request.POST['password']
        confirm_password = request.POST['confirm_password']

        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return redirect('signup')

        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already taken.")
            return redirect('signup')

        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already registered.")
            return redirect('signup')

        # Create user and virtual funds in a transaction
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=username, email=email, password=password)
                VirtualFunds.objects.create(user=user)  # Create virtual funds for new user
                messages.success(request, "Signup successful. You can now log in.")
                login(request, user)  # Optional: log in directly
                return redirect('dashboard')
        except Exception as e:
            messages.error(request, "An error occurred during signup. Please try again.")
            return redirect('signup')

    return render(request, 'core/signup.html')


def logout_view(request):
    logout(request)
    messages.success(request, "You have been successfully logged out.")
    return redirect('login')



@login_required
def dashboard_view(request):
    # Get user's portfolio
    portfolio_items = Portfolio.objects.filter(user=request.user)
    total_portfolio_value = Decimal('0.00')
    portfolio_data = []
    top_performers = []
    has_offline_data = False  # Flag to track if we're using any offline data
    has_missing_data = False  # Flag to track if any data is completely unavailable
    stocks_with_data = 0  # Counter for stocks with any kind of price data
    total_stocks = len(portfolio_items)  # Total number of stocks in portfolio
    
    # Calculate portfolio value and prepare data for chart
    for item in portfolio_items:
        try:
            # Get stock data with fallback
            data, is_live = get_stock_data_with_fallback(item.stock_symbol)
            
            if data:
                stocks_with_data += 1
                current_price = data['current_price']
                current_value = item.quantity * current_price
                total_portfolio_value += current_value
                
                # Calculate profit/loss
                pl_amount = current_value - item.total_invested
                pl_percentage = (pl_amount / item.total_invested * 100) if item.total_invested > 0 else 0
                
                portfolio_data.append({
                    'symbol': item.stock_symbol,
                    'value': float(current_value),
                    'pl_percentage': float(pl_percentage),
                    'pl_amount': float(pl_amount),
                    'is_live': is_live
                })
                
                # Add to top performers list
                top_performers.append({
                    'symbol': item.stock_symbol,
                    'pl_percentage': float(pl_percentage),
                    'pl_amount': float(pl_amount),
                    'current_value': float(current_value),
                    'current_price': float(current_price),
                    'is_live': is_live
                })
                
                if not is_live:
                    has_offline_data = True
            else:
                has_missing_data = True
                
        except Exception:
            has_missing_data = True
            continue

    # Sort and get top 3 performers (only if we have data)
    if top_performers:
        top_performers = sorted(top_performers, key=lambda x: x['pl_percentage'], reverse=True)[:3]

    # Get virtual funds
    virtual_funds = request.user.virtual_funds.balance

    # Calculate total assets
    total_assets = virtual_funds + total_portfolio_value

    # Prepare transaction history chart data (for fallback)
    # Get transactions from the last 7 days
    seven_days_ago = timezone.now() - timezone.timedelta(days=7)
    transaction_history = (
        Transaction.objects.filter(
            user=request.user,
            transaction_date__gte=seven_days_ago
        )
        .annotate(date=TruncDate('transaction_date'))
        .values('date', 'transaction_type')
        .annotate(count=Count('id'))
        .order_by('date', 'transaction_type')
    )

    transaction_chart_data = {
        'dates': [],
        'buy_counts': [],
        'sell_counts': []
    }

    # Process transaction data for the chart
    current_date = seven_days_ago.date()
    end_date = timezone.now().date()
    
    while current_date <= end_date:
        transaction_chart_data['dates'].append(current_date.strftime('%Y-%m-%d'))
        
        # Get counts for this date
        buy_count = 0
        sell_count = 0
        for t in transaction_history:
            if t['date'] == current_date:
                if t['transaction_type'] == 'BUY':
                    buy_count = t['count']
                else:
                    sell_count = t['count']
        
        transaction_chart_data['buy_counts'].append(buy_count)
        transaction_chart_data['sell_counts'].append(sell_count)
        current_date += timezone.timedelta(days=1)

    # Get recent transactions (last 5)
    recent_transactions = Transaction.objects.filter(user=request.user).order_by('-transaction_date')[:5]

    # Determine which chart to show
    show_live_chart = stocks_with_data > 0 and not has_missing_data

    # Get watchlist preview with fallback data
    watchlist_items = []
    watchlist_data_unavailable = False
    
    for item in Watchlist.objects.filter(user=request.user)[:3]:
        try:
            data, is_live = get_stock_data_with_fallback(item.stock_symbol)
            if data:
                watchlist_items.append({
                    'symbol': item.stock_symbol,
                    'price': float(data['current_price']),
                    'change': float(data['change_percent']) if is_live else None,
                    'is_live': is_live
                })
            else:
                watchlist_data_unavailable = True
        except Exception:
            watchlist_data_unavailable = True
            continue

    # Generate investment suggestions
    suggestions = []
    if top_performers:
        for performer in top_performers:
            if performer['pl_percentage'] >= 10:
                suggestions.append(f"Consider booking profits in {performer['symbol']} as it's up {performer['pl_percentage']:.1f}%")

    # Get market news
    try:
        default_news = [
            {"headline": "Markets end higher led by IT, bank stocks", "source": "Default", "date": "Today"},
            {"headline": "Sensex, Nifty close at record highs", "source": "Default", "date": "Today"},
            {"headline": "FIIs remain net buyers in Indian markets", "source": "Default", "date": "Today"}
        ]
        market_news = default_news
    except Exception:
        market_news = default_news

    context = {
        'virtual_funds': virtual_funds,
        'total_portfolio_value': total_portfolio_value,
        'total_assets': total_assets,
        'portfolio_data': portfolio_data,
        'top_performers': top_performers,
        'recent_transactions': recent_transactions,
        'watchlist_items': watchlist_items,
        'suggestions': suggestions[:2],  # Limit to 2 suggestions
        'market_news': market_news[:5],  # Limit to 5 news items
        'last_updated': timezone.now(),
        'has_offline_data': has_offline_data,
        'has_missing_data': has_missing_data,
        'watchlist_data_unavailable': watchlist_data_unavailable,
        'stocks_with_data': stocks_with_data,
        'total_stocks': total_stocks,
        'all_data_available': stocks_with_data == total_stocks,
        'show_live_chart': show_live_chart,
        'transaction_chart_data': transaction_chart_data
    }

    return render(request, 'core/dashboard.html', context)


@login_required
def explore_stocks_view(request):
    # Get user's watchlist symbols
    user_watchlist_symbols = set(Watchlist.objects.filter(user=request.user).values_list('stock_symbol', flat=True))
    
    context = {
        'stocks': [],
        'suggestions_by_sector': INDIAN_STOCKS_BY_SECTOR,
        'user_watchlist': user_watchlist_symbols
    }
    
    if request.method == 'POST':
        search_term = request.POST.get('symbol', '').strip()
        search_term_lower = search_term.lower()
        
        # Find matching symbols
        matching_symbols = []
        for sector_stocks in INDIAN_STOCKS_BY_SECTOR.values():
            for symbol, name in sector_stocks.items():
                if (search_term_lower in symbol.lower() or 
                    search_term_lower in name.lower()):
                    matching_symbols.append(symbol)
        
        # Fetch data for matching symbols
        for symbol in list(matching_symbols)[:5]:
            data, is_live = get_stock_data_with_fallback(symbol)
            if data:
                stock_data = {
                    'symbol': data['symbol'],
                    'name': data['name'],
                    'price': data['current_price'],
                    'change': data['change_percent'],
                    'volume': data['volume'],
                    'market_cap': data['market_cap'],
                    'pe_ratio': data['pe_ratio'],
                    'day_high': data['day_high'],
                    'day_low': data['day_low'],
                    'live': is_live
                }
                context['stocks'].append(stock_data)
    
    # Add default stocks if no search has been made
    if not context['stocks']:
        default_symbols = ['RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'HINDUNILVR']
        for symbol in default_symbols:
            data, is_live = get_stock_data_with_fallback(symbol)
            if data:
                stock_data = {
                    'symbol': data['symbol'],
                    'name': data['name'],
                    'price': data['current_price'],
                    'change': data['change_percent'],
                    'volume': data['volume'],
                    'market_cap': data['market_cap'],
                    'pe_ratio': data['pe_ratio'],
                    'day_high': data['day_high'],
                    'day_low': data['day_low'],
                    'live': is_live
                }
                context['stocks'].append(stock_data)
    
    return render(request, 'core/explore_stocks.html', context)




def index_view(request):
    return render(request, 'core/index.html')

from .models import Watchlist
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

@login_required
def watchlist_view(request):
    user_watchlist = Watchlist.objects.filter(user=request.user)
    watchlist_data = []

    for item in user_watchlist:
        try:
            stock = yf.Ticker(f"{item.stock_symbol}.NS")
            info = stock.info
            stock_data = {
                'symbol': item.stock_symbol,
                'name': info.get('longName', 'N/A'),
                'price': info.get('currentPrice', info.get('regularMarketPrice', 'N/A')),
                'change': info.get('regularMarketChangePercent', 'N/A'),
                'volume': info.get('volume', 'N/A'),
                'market_cap': info.get('marketCap', 'N/A'),
                'pe_ratio': info.get('trailingPE', 'N/A'),
            }
            watchlist_data.append(stock_data)
        except Exception:
            continue

    return render(request, 'core/watchlist.html', {'watchlist': watchlist_data})


@require_POST
@login_required
def add_to_watchlist(request):
    symbol = request.POST.get('symbol', '').upper()
    if symbol:
        Watchlist.objects.get_or_create(user=request.user, stock_symbol=symbol)
    return redirect('explore_stocks')


@require_POST
@login_required
def remove_from_watchlist(request):
    symbol = request.POST.get('symbol', '').upper()
    if symbol:
        Watchlist.objects.filter(user=request.user, stock_symbol=symbol).delete()
    return redirect('watchlist')

@login_required
def portfolio_view(request):
    # Get user's virtual funds
    virtual_funds, created = VirtualFunds.objects.get_or_create(user=request.user)
    
    # Get user's portfolio
    portfolio_items = Portfolio.objects.filter(user=request.user)
    
    portfolio_data = []
    total_portfolio_value = Decimal('0.0')
    total_invested = Decimal('0.0')
    total_profit_loss = Decimal('0.0')
    
    for item in portfolio_items:
        # Initialize with basic portfolio data that we always have
        stock_data = {
            'symbol': item.stock_symbol,
            'quantity': item.quantity,
            'avg_price': item.average_buy_price,
            'total_invested': item.total_invested,
            'has_price_data': False,  # Flag to indicate if we have any price data
            'data_status': 'unavailable'  # Status: 'live', 'offline', or 'unavailable'
        }
        
        try:
            # Try to get stock data with fallback
            data, is_live = get_stock_data_with_fallback(item.stock_symbol)
            
            if data:
                # We have either live or fallback data
                current_price = data['current_price']
                current_value = item.quantity * current_price
                profit_loss = current_value - item.total_invested
                profit_loss_percentage = (profit_loss / item.total_invested * 100) if item.total_invested else Decimal('0.0')
                
                stock_data.update({
                    'current_price': current_price,
                    'current_value': current_value,
                    'profit_loss': profit_loss,
                    'profit_loss_percentage': profit_loss_percentage,
                    'has_price_data': True,
                    'data_status': 'live' if is_live else 'offline'
                })
                
                # Update totals only if we have price data
                total_portfolio_value += current_value
                total_invested += item.total_invested
                total_profit_loss += profit_loss
            else:
                # Neither live nor fallback data available
                stock_data.update({
                    'current_price': None,
                    'current_value': None,
                    'profit_loss': None,
                    'profit_loss_percentage': None,
                    'has_price_data': False,
                    'data_status': 'unavailable'
                })
                # Still add total_invested to the total
                total_invested += item.total_invested
                
        except Exception as e:
            # In case of any error, keep the stock in the list but mark data as unavailable
            stock_data.update({
                'current_price': None,
                'current_value': None,
                'profit_loss': None,
                'profit_loss_percentage': None,
                'has_price_data': False,
                'data_status': 'unavailable'
            })
            # Still add total_invested to the total
            total_invested += item.total_invested
            messages.error(request, f"Error fetching data for {item.stock_symbol}: {str(e)}")
        
        portfolio_data.append(stock_data)
    
    # Calculate overall profit/loss percentage only if we have some portfolio value
    if total_portfolio_value > 0 and total_invested > 0:
        overall_profit_loss_percentage = (total_profit_loss / total_invested * 100)
    else:
        overall_profit_loss_percentage = Decimal('0.0')
    
    context = {
        'portfolio': portfolio_data,
        'virtual_funds': virtual_funds.balance,
        'total_portfolio_value': total_portfolio_value,
        'total_invested': total_invested,
        'total_profit_loss': total_profit_loss,
        'overall_profit_loss_percentage': overall_profit_loss_percentage,
        'total_assets': virtual_funds.balance + total_portfolio_value
    }
    
    return render(request, 'core/portfolio.html', context)

@login_required
@require_POST
def trade_stock(request):
    try:
        with transaction.atomic():
            symbol = request.POST.get('symbol')
            quantity = int(request.POST.get('quantity', 0))
            trade_type = request.POST.get('trade_type')  # 'BUY' or 'SELL'
            
            if not symbol or not quantity or not trade_type:
                return JsonResponse({'error': 'Invalid parameters'}, status=400)
            
            if quantity <= 0:
                return JsonResponse({'error': 'Quantity must be positive'}, status=400)
            
            # Get current stock price
            stock = yf.Ticker(f"{symbol}.NS")
            info = stock.info
            
            # Ensure proper decimal conversion for the price
            try:
                current_price = Decimal(str(info.get('currentPrice', info.get('regularMarketPrice', 0))))
                current_price = current_price.quantize(Decimal('0.01'))  # Round to 2 decimal places
            except (TypeError, ValueError):
                return JsonResponse({'error': 'Unable to fetch current price'}, status=400)
            
            if not current_price or current_price <= 0:
                return JsonResponse({'error': 'Invalid stock price'}, status=400)
            
            # Calculate total with proper decimal precision
            total_amount = (current_price * Decimal(str(quantity))).quantize(Decimal('0.01'))
            
            try:
                # For SELL orders, check if user has enough stocks
                if trade_type == 'SELL':
                    portfolio = Portfolio.objects.filter(user=request.user, stock_symbol=symbol).first()
                    if not portfolio or portfolio.quantity < quantity:
                        return JsonResponse({
                            'error': f'Insufficient stocks. Required: {quantity}, Available: {portfolio.quantity if portfolio else 0}'
                        }, status=400)
                
                # Create the transaction (this will handle the balance update atomically)
                new_transaction = Transaction.objects.create(
                    user=request.user,
                    stock_symbol=symbol,
                    transaction_type=trade_type,
                    price=current_price,
                    quantity=quantity,
                    total_amount=total_amount,
                    is_virtual=True
                )
                
                # Update portfolio
                if trade_type == 'BUY':
                    portfolio, created = Portfolio.objects.get_or_create(
                        user=request.user,
                        stock_symbol=symbol,
                        defaults={
                            'quantity': 0,
                            'average_buy_price': Decimal('0'),
                            'total_invested': Decimal('0')
                        }
                    )
                    
                    # Update portfolio with proper decimal handling
                    new_total = (portfolio.total_invested + total_amount).quantize(Decimal('0.01'))
                    new_quantity = portfolio.quantity + quantity
                    portfolio.average_buy_price = (new_total / Decimal(str(new_quantity))).quantize(Decimal('0.01'))
                    portfolio.quantity = new_quantity
                    portfolio.total_invested = new_total
                    portfolio.save()
                    
                else:  # SELL
                    portfolio.quantity -= quantity
                    if portfolio.quantity == 0:
                        portfolio.delete()
                    else:
                        portfolio.total_invested = (portfolio.average_buy_price * Decimal(str(portfolio.quantity))).quantize(Decimal('0.01'))
                        portfolio.save()
                
                # Get the final balance
                final_balance = VirtualFunds.get_user_balance(request.user)
                
                return JsonResponse({
                    'success': True,
                    'message': f'Successfully {trade_type.lower()}ed {quantity} shares of {symbol}',
                    'new_balance': float(final_balance)
                })
                
            except ValidationError as e:
                return JsonResponse({'error': str(e)}, status=400)
            
    except Exception as e:
        print(f"Trade error: {str(e)}")  # Add error logging
        return JsonResponse({'error': str(e)}, status=400)

@login_required
def transaction_history(request):
    transactions = Transaction.objects.filter(
        user=request.user,
        is_virtual=True
    ).order_by('-transaction_date')
    
    return render(request, 'core/transactions.html', {
        'transactions': transactions
    })

@login_required
@require_POST
def add_virtual_funds(request):
    try:
        amount = Decimal(request.POST.get('amount', '0'))
        if amount <= 0:
            return JsonResponse({'error': 'Amount must be greater than 0'}, status=400)
        
        virtual_funds = VirtualFunds.objects.get_or_create(user=request.user)[0]
        virtual_funds.balance += amount
        virtual_funds.save()
        
        messages.success(request, f'Successfully added ₹{amount:,.2f} to your virtual funds')
        return JsonResponse({
            'success': True,
            'new_balance': float(virtual_funds.balance)
        })
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Invalid amount'}, status=400)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

@login_required
def initialize_virtual_funds(request):
    try:
        virtual_funds, created = VirtualFunds.objects.get_or_create(user=request.user)
        if created:
            messages.success(request, "Virtual funds have been initialized with ₹10,00,000")
        return redirect('portfolio')
    except Exception as e:
        messages.error(request, "An error occurred while initializing virtual funds")
        return redirect('dashboard')

@require_http_methods(["GET"])
def search_stocks_api(request):
    """
    API endpoint for searching stocks
    """
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'error': 'Query parameter is required'}, status=400)
    
    if len(query) < 2:
        return JsonResponse({'error': 'Query must be at least 2 characters long'}, status=400)
    
    results = search_stocks(query)
    return JsonResponse({'results': results})

# Update your existing Portfolio/Watchlist save methods to use validation
class WatchlistView(LoginRequiredMixin, View):
    def post(self, request):
        symbol = request.POST.get('symbol')
        if not symbol:
            messages.error(request, 'Stock symbol is required')
            return redirect('watchlist')
        
        # Validate stock symbol
        if not is_valid_stock(symbol):
            messages.error(request, 'Invalid stock symbol')
            return redirect('watchlist')
        
        # Create watchlist entry
        Watchlist.objects.get_or_create(user=request.user, symbol=symbol)
        messages.success(request, f'{symbol} added to watchlist')
        return redirect('watchlist')

# Similarly for Portfolio
class PortfolioView(LoginRequiredMixin, View):
    def post(self, request):
        symbol = request.POST.get('symbol')
        quantity = request.POST.get('quantity')
        
        if not symbol or not quantity:
            messages.error(request, 'Both symbol and quantity are required')
            return redirect('portfolio')
        
        try:
            quantity = int(quantity)
            if quantity <= 0:
                raise ValueError
        except ValueError:
            messages.error(request, 'Invalid quantity')
            return redirect('portfolio')
        
        # Validate stock symbol
        if not is_valid_stock(symbol):
            messages.error(request, 'Invalid stock symbol')
            return redirect('portfolio')
        
        # Create portfolio entry
        Portfolio.objects.create(
            user=request.user,
            symbol=symbol,
            quantity=quantity
        )
        messages.success(request, f'Added {quantity} shares of {symbol} to portfolio')
        return redirect('portfolio')

@login_required
def advanced_search_view(request):
    """Advanced stock search view with filters"""
    context = {
        'sectors': list(INDIAN_STOCKS_BY_SECTOR.keys()),  # Use the sectors from the existing dictionary
        'example_searches': get_example_searches(),
        'results': [],
        'applied_filters': {}
    }
    
    if request.GET.get('q'):
        filters = {
            'sector': request.GET.get('sector'),
            'min_market_cap': request.GET.get('min_market_cap'),
            'max_pe': request.GET.get('max_pe'),
            'min_price': request.GET.get('min_price'),
            'max_price': request.GET.get('max_price'),
            'exchange': request.GET.get('exchange'),
            'sort_by': request.GET.get('sort_by', 'market_cap'),
            'sort_order': request.GET.get('sort_order', 'desc')
        }
        
        # Remove None and empty values
        filters = {k: v for k, v in filters.items() if v is not None and v != ''}
        
        results = search_stocks(request.GET['q'], filters)
        context['results'] = results
        context['applied_filters'] = filters
        
        if not results:
            messages.info(request, "No stocks found matching your criteria. Try adjusting your search or filters.")
    
    return render(request, 'core/advanced_search.html', context)

def seasonal_analysis_view(request, symbol):
    """View for displaying seasonal analysis of a stock"""
    # Add .NS suffix if not present for NSE stocks
    if not symbol.endswith('.NS') and not symbol.endswith('.BO'):
        symbol = f"{symbol}.NS"
    
    # Get analysis results with plot
    results = analyze_seasonal_trends(symbol, years=10, plot=True)
    
    context = {
        'symbol': symbol,
        'results': results,
        'error': results.get('error'),
        'plot_data': results.get('plot'),  # This will be the base64 encoded plot
        'monthly_stats': results.get('monthly_stats', [])
    }
    
    return render(request, 'core/seasonal_analysis.html', context)

@login_required
def stock_detail_view(request, symbol):
    """View for displaying detailed information about a stock"""
    try:
        # Add .NS suffix if not present for NSE stocks
        if not symbol.endswith('.NS') and not symbol.endswith('.BO'):
            symbol = f"{symbol}.NS"
        
        # Get stock information
        stock = yf.Ticker(symbol)
        info = stock.info
        
        if not info:
            messages.error(request, f"Could not fetch information for {symbol}")
            return redirect('explore_stocks')
        
        # Check if stock is in user's watchlist
        in_watchlist = Watchlist.objects.filter(user=request.user, stock_symbol=symbol.replace('.NS', '')).exists()
        
        # Get user's portfolio data for this stock
        portfolio_item = Portfolio.objects.filter(user=request.user, stock_symbol=symbol.replace('.NS', '')).first()
        
        # Format the data
        stock_info = {
            'symbol': symbol.replace('.NS', ''),
            'name': info.get('longName', 'N/A'),
            'price': info.get('currentPrice', info.get('regularMarketPrice', 'N/A')),
            'change': info.get('regularMarketChangePercent', 'N/A'),
            'volume': info.get('volume', 'N/A'),
            'market_cap': info.get('marketCap', 'N/A'),
            'pe_ratio': info.get('trailingPE', 'N/A'),
            'eps': info.get('trailingEps', 'N/A'),
            'dividend_yield': info.get('dividendYield', 'N/A'),
            'day_high': info.get('dayHigh', 'N/A'),
            'day_low': info.get('dayLow', 'N/A'),
            '52_week_high': info.get('fiftyTwoWeekHigh', 'N/A'),
            '52_week_low': info.get('fiftyTwoWeekLow', 'N/A'),
            'description': info.get('longBusinessSummary', 'N/A'),
        }
        
        context = {
            'stock_info': stock_info,
            'in_watchlist': in_watchlist,
            'portfolio_item': portfolio_item,
        }
        
        return render(request, 'core/stock_detail.html', context)
        
    except Exception as e:
        messages.error(request, f"Error fetching stock details: {str(e)}")
        return redirect('explore_stocks')

def technical_analysis_view(request, symbol):
    """View for displaying technical analysis of a stock"""
    # Add .NS suffix if not present for NSE stocks
    if not symbol.endswith('.NS') and not symbol.endswith('.BO'):
        symbol = f"{symbol}.NS"
    
    # Get technical analysis results
    results = calculate_technical_indicators(symbol)
    
    context = {
        'symbol': symbol.replace('.NS', ''),
        'results': results,
        'error': results.get('error'),
    }
    
    return render(request, 'core/technical_analysis.html', context)

def fundamental_analysis_view(request, symbol):
    """View for displaying fundamental analysis of a stock"""
    # Add .NS suffix if not present for NSE stocks
    if not symbol.endswith('.NS') and not symbol.endswith('.BO'):
        symbol = f"{symbol}.NS"
    
    # Get fundamental analysis results
    results = calculate_fundamental_metrics(symbol)
    
    context = {
        'symbol': symbol.replace('.NS', ''),
        'results': results,
        'error': results.get('error'),
    }
    
    return render(request, 'core/fundamental_analysis.html', context)

@login_required
def export_portfolio_excel(request):
    # Create a new workbook and select the active sheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Portfolio"

    # Add headers
    headers = ['Stock Symbol', 'Quantity', 'Avg Buy Price', 'Total Invested', 
              'Current Price', 'Current Value', 'Profit/Loss', 'P/L %', 'Data Status']
    ws.append(headers)

    # Get user's portfolio
    portfolio_items = Portfolio.objects.filter(user=request.user)
    
    # Add data rows
    for item in portfolio_items:
        # Initialize with basic portfolio data
        row_data = [
            item.stock_symbol,
            item.quantity,
            float(item.average_buy_price),
            float(item.total_invested)
        ]
        
        try:
            # Get stock data with fallback
            data, is_live = get_stock_data_with_fallback(item.stock_symbol)
            
            if data:
                # We have either live or fallback data
                current_price = data['current_price']
                current_value = item.quantity * current_price
                profit_loss = current_value - item.total_invested
                pl_percentage = (profit_loss / item.total_invested * 100) if item.total_invested > 0 else Decimal('0.0')
                
                row_data.extend([
                    float(current_price),
                    float(current_value),
                    float(profit_loss),
                    float(pl_percentage),
                    'Live' if is_live else 'Offline'
                ])
            else:
                # No price data available
                row_data.extend([
                    'N/A',
                    'N/A',
                    'N/A',
                    'N/A',
                    'Data Unavailable'
                ])
            
        except Exception as e:
            # Handle errors by showing N/A for price-dependent fields
            row_data.extend([
                'N/A',
                'N/A',
                'N/A',
                'N/A',
                'Data Unavailable'
            ])
        
        ws.append(row_data)

    # Set column widths
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = (max_length + 2)
        ws.column_dimensions[column].width = adjusted_width

    # Create the HttpResponse with Excel content type
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename=portfolio.xlsx'

    # Save the workbook to the response
    wb.save(response)
    return response

@login_required
def export_portfolio_pdf(request):
    # Get user's portfolio
    portfolio_items = Portfolio.objects.filter(user=request.user)
    portfolio_data = []
    total_portfolio_value = Decimal('0.0')
    total_invested = Decimal('0.0')
    
    for item in portfolio_items:
        try:
            # Get stock data with fallback
            data, is_live = get_stock_data_with_fallback(item.stock_symbol)
            if not data:
                continue
                
            current_price = data['current_price']
            
            # Calculate values
            current_value = item.quantity * current_price
            profit_loss = current_value - item.total_invested
            pl_percentage = (profit_loss / item.total_invested * 100) if item.total_invested > 0 else Decimal('0.0')
            
            portfolio_data.append({
                'symbol': item.stock_symbol,
                'quantity': item.quantity,
                'avg_price': item.average_buy_price,
                'total_invested': item.total_invested,
                'current_price': current_price,
                'current_value': current_value,
                'profit_loss': profit_loss,
                'profit_loss_percentage': pl_percentage,
                'is_live': is_live  # Add flag to indicate if data is live
            })
            
            total_portfolio_value += current_value
            total_invested += item.total_invested
            
        except Exception as e:
            continue
    
    # Calculate overall profit/loss
    total_profit_loss = total_portfolio_value - total_invested
    overall_profit_loss_percentage = (total_profit_loss / total_invested * 100) if total_invested > 0 else Decimal('0.0')
    
    # Prepare context for the template
    context = {
        'portfolio': portfolio_data,
        'total_portfolio_value': total_portfolio_value,
        'total_invested': total_invested,
        'total_profit_loss': total_profit_loss,
        'overall_profit_loss_percentage': overall_profit_loss_percentage,
        'generated_date': timezone.now().strftime('%B %d, %Y %H:%M %Z')
    }
    
    # Render the template to string
    html_string = render_to_string('core/portfolio_pdf.html', context)
    
    # Define path to wkhtmltopdf executable
    config = pdfkit.configuration(wkhtmltopdf='C:\\Program Files\\wkhtmltopdf\\bin\\wkhtmltopdf.exe')
    
    # PDF options for better formatting
    options = {
        'page-size': 'A4',
        'margin-top': '0.75in',
        'margin-right': '0.75in',
        'margin-bottom': '0.75in',
        'margin-left': '0.75in',
        'encoding': "UTF-8",
        'no-outline': None
    }
    
    try:
        # Create the PDF
        pdf = pdfkit.from_string(html_string, False, options=options, configuration=config)
        
        # Create the HTTP response
        response = HttpResponse(content_type='application/pdf')
        response['Content-Disposition'] = 'attachment; filename="portfolio.pdf"'
        response.write(pdf)
        return response
        
    except Exception as e:
        messages.error(request, "Error generating PDF. Please try again later.")
        return redirect('portfolio')
