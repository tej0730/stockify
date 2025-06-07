from django.contrib import admin
from .models import UserProfile, Stock, Watchlist, Portfolio, Transaction, VirtualFunds, PriceAlert
from decimal import Decimal
from .models import FallbackStockData  # Make sure this import is at the top


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone_number', 'created_at')
    search_fields = ('user__username', 'phone_number')
    list_filter = ('created_at',)

@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ('symbol', 'name', 'sector', 'last_updated')
    search_fields = ('symbol', 'name', 'sector')
    list_filter = ('sector',)

@admin.register(Watchlist)
class WatchlistAdmin(admin.ModelAdmin):
    list_display = ('user', 'stock_symbol', 'added_at')
    search_fields = ('user__username', 'stock_symbol')
    list_filter = ('added_at',)

@admin.register(Portfolio)
class PortfolioAdmin(admin.ModelAdmin):
    list_display = ('user', 'stock_symbol', 'quantity', 'average_buy_price', 'total_invested', 'updated_at')
    search_fields = ('user__username', 'stock_symbol')
    list_filter = ('created_at', 'updated_at')

@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('user', 'stock_symbol', 'transaction_type', 'price', 'quantity', 'total_amount', 'transaction_date')
    search_fields = ('user__username', 'stock_symbol')
    list_filter = ('transaction_type', 'transaction_date')

@admin.register(PriceAlert)
class PriceAlertAdmin(admin.ModelAdmin):
    list_display = ('user', 'stock_symbol', 'target_price', 'is_triggered', 'created_at')
    search_fields = ('user__username', 'stock_symbol')
    list_filter = ('is_triggered', 'created_at')

@admin.register(VirtualFunds)
class VirtualFundsAdmin(admin.ModelAdmin):
    list_display = ('user', 'balance', 'last_updated')
    list_filter = ('last_updated',)
    search_fields = ('user__username',)
    readonly_fields = ('last_updated',)
    
    def save_model(self, request, obj, form, change):
        # Ensure balance is properly formatted as Decimal
        if obj.balance:
            obj.balance = Decimal(str(obj.balance)).quantize(Decimal('0.01'))
        super().save_model(request, obj, form, change)
@admin.register(FallbackStockData)
class FallbackStockDataAdmin(admin.ModelAdmin):
    list_display = ('symbol', 'name', 'last_price', 'day_high', 'day_low', 'market_cap', 'pe_ratio', 'last_updated')
    search_fields = ('symbol', 'name')
    list_filter = ('last_updated',)
    readonly_fields = ('last_updated',)