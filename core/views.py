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
from django.http import JsonResponse
from .models import VirtualFunds, Portfolio, Transaction, Watchlist
from django.views.decorators.http import require_http_methods
from .utils import search_stocks, is_valid_stock, get_example_searches, SECTORS, INDIAN_STOCKS_BY_SECTOR, analyze_seasonal_trends, calculate_technical_indicators, calculate_fundamental_metrics
from django.core.exceptions import ValidationError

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
    return render(request, 'core/dashboard.html')


@login_required
def explore_stocks_view(request):
    # Get user's watchlist symbols
    user_watchlist_symbols = set(Watchlist.objects.filter(user=request.user).values_list('stock_symbol', flat=True))
    
    context = {
        'stocks': [],
        'suggestions_by_sector': INDIAN_STOCKS_BY_SECTOR,  # Pass the grouped suggestions
        'user_watchlist': user_watchlist_symbols  # Add user's watchlist to context
    }
    
    if request.method == 'POST':
        search_term = request.POST.get('symbol', '').strip()
        search_term_lower = search_term.lower()
        
        # Find matching stocks
        matching_symbols = set()
        
        # 1. Direct symbol matches
        matching_symbols.update(
            symbol for symbol in INDIAN_STOCKS.keys() 
            if search_term_lower in symbol.lower()
        )
        
        # 2. Company name matches
        matching_symbols.update(
            symbol for symbol, name in INDIAN_STOCKS.items() 
            if search_term_lower in name.lower()
        )
        
        # 3. Group company matches
        for group, symbols in COMPANY_GROUPS.items():
            if search_term_lower in group:
                matching_symbols.update(symbols)
        
        # If no matches found but search term exists
        if not matching_symbols and search_term:
            try:
                # Try with .NS suffix
                stock = yf.Ticker(f"{search_term.upper()}.NS")
                info = stock.info
                if info and 'symbol' in info:
                    matching_symbols.add(search_term.upper())
            except Exception:
                pass
        
        # Fetch data for matching symbols
        for symbol in list(matching_symbols)[:5]:  # Limit to 5 stocks for performance
            try:
                stock = yf.Ticker(f"{symbol}.NS")
                info = stock.info
                
                if not info:
                    continue
                
                stock_data = {
                    'symbol': symbol,
                    'name': INDIAN_STOCKS.get(symbol, info.get('longName', 'N/A')),
                    'price': info.get('currentPrice', info.get('regularMarketPrice', 'N/A')),
                    'change': info.get('regularMarketChangePercent', 'N/A'),
                    'volume': info.get('volume', 'N/A'),
                    'market_cap': info.get('marketCap', 'N/A'),
                    'pe_ratio': info.get('trailingPE', 'N/A'),
                    'day_high': info.get('dayHigh', 'N/A'),
                    'day_low': info.get('dayLow', 'N/A')
                }
                
                context['stocks'].append(stock_data)
                
            except Exception:
                continue
        
        if not context['stocks']:
            messages.warning(request, f"No stocks found matching '{search_term}'. Try another search term.")
    
    # Add default stocks if no search has been made
    if not context['stocks']:
        default_symbols = ['RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'HINDUNILVR']
        for symbol in default_symbols:
            try:
                stock = yf.Ticker(f"{symbol}.NS")
                info = stock.info
                if info:
                    stock_data = {
                        'symbol': symbol,
                        'name': INDIAN_STOCKS.get(symbol, info.get('longName', 'N/A')),
                        'price': info.get('currentPrice', info.get('regularMarketPrice', 'N/A')),
                        'change': info.get('regularMarketChangePercent', 'N/A'),
                        'volume': info.get('volume', 'N/A'),
                        'market_cap': info.get('marketCap', 'N/A'),
                        'pe_ratio': info.get('trailingPE', 'N/A')
                    }
                    context['stocks'].append(stock_data)
            except Exception:
                continue
    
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
        try:
            stock = yf.Ticker(f"{item.stock_symbol}.NS")
            info = stock.info
            current_price = Decimal(str(info.get('currentPrice', info.get('regularMarketPrice', 0))))
            
            # Convert float values to Decimal for calculations
            total_invested_per_stock = Decimal(str(item.total_invested))
            quantity = Decimal(str(item.quantity))
            avg_price = Decimal(str(item.average_buy_price))
            
            current_value = current_price * quantity
            profit_loss = current_value - total_invested_per_stock
            profit_loss_percentage = (profit_loss / total_invested_per_stock * 100) if total_invested_per_stock else Decimal('0.0')
            
            portfolio_data.append({
                'symbol': item.stock_symbol,
                'quantity': quantity,
                'avg_price': avg_price,
                'total_invested': total_invested_per_stock,
                'current_price': current_price,
                'current_value': current_value,
                'profit_loss': profit_loss,
                'profit_loss_percentage': profit_loss_percentage
            })
            
            # Update totals
            total_portfolio_value += current_value
            total_invested += total_invested_per_stock
            total_profit_loss += profit_loss
            
        except Exception as e:
            messages.error(request, f"Error fetching data for {item.stock_symbol}: {str(e)}")
            continue
    
    # Calculate overall profit/loss percentage
    overall_profit_loss_percentage = (total_profit_loss / total_invested * 100) if total_invested else Decimal('0.0')
    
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
