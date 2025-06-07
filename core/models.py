from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from decimal import Decimal
from django.db import transaction

# ----------------------------------------
# Optional: Extend User using OneToOne if you want profile data
# ----------------------------------------
class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Profile: {self.user.username}"


# ----------------------------------------
# Stock Model to store stock information
# ----------------------------------------
class Stock(models.Model):
    symbol = models.CharField(max_length=20, unique=True)  # E.g., TCS.NS, RELIANCE.NS
    name = models.CharField(max_length=100, blank=True, null=True)
    sector = models.CharField(max_length=100, blank=True, null=True)
    current_price = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    day_high = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    day_low = models.DecimalField(max_digits=20, decimal_places=2, null=True)
    volume = models.BigIntegerField(null=True)
    market_cap = models.DecimalField(max_digits=30, decimal_places=2, null=True)
    pe_ratio = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    eps = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    dividend_yield = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    last_updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.symbol} - {self.name}"

    class Meta:
        indexes = [
            models.Index(fields=['symbol']),
            models.Index(fields=['sector']),
        ]


# ----------------------------------------
# Watchlist: Tracks stocks a user is watching
# ----------------------------------------
class Watchlist(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="watchlist")
    stock_symbol = models.CharField(max_length=20)  # E.g., INFY
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} watching {self.stock_symbol}"

    class Meta:
        unique_together = ('user', 'stock_symbol')  # No duplicates


# ----------------------------------------
# Portfolio: Stores user's current holdings
# ----------------------------------------
class Portfolio(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='portfolio')
    stock_symbol = models.CharField(max_length=20)
    quantity = models.PositiveIntegerField()
    average_buy_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_invested = models.DecimalField(max_digits=15, decimal_places=2)  # quantity * average_buy_price
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def current_value(self, current_price):
        return Decimal(str(self.quantity)) * Decimal(str(current_price))

    def __str__(self):
        return f"{self.user.username} holds {self.quantity} x {self.stock_symbol}"


# ----------------------------------------
# VirtualFunds: Manages user's virtual currency
# ----------------------------------------
class VirtualFunds(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="virtual_funds")
    balance = models.DecimalField(max_digits=15, decimal_places=2, default=1000000.00)  # Start with 10 Lakh virtual currency
    last_updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username}'s Virtual Balance: ₹{self.balance}"

    @classmethod
    def get_user_balance(cls, user):
        """Get user's current balance with proper decimal handling"""
        try:
            virtual_funds = cls.objects.get(user=user)
            return virtual_funds.balance.quantize(Decimal('0.01'))
        except cls.DoesNotExist:
            return Decimal('0.00')

    def validate_and_update_balance(self, amount, operation='withdraw'):
        """
        Validate and update balance in a single atomic operation
        
        Args:
            amount (Decimal): Amount to withdraw/deposit
            operation (str): Either 'withdraw' or 'deposit'
            
        Returns:
            Decimal: New balance after operation
            
        Raises:
            ValidationError: If operation would result in invalid balance
        """
        if not isinstance(amount, Decimal):
            amount = Decimal(str(amount))
        amount = amount.quantize(Decimal('0.01'))
        
        if amount <= 0:
            raise ValidationError(f"Amount must be positive. Got: ₹{amount}")
        
        with transaction.atomic():
            # Lock this instance and get fresh data
            virtual_funds = VirtualFunds.objects.select_for_update().get(pk=self.pk)
            current_balance = virtual_funds.balance.quantize(Decimal('0.01'))
            
            if operation == 'withdraw':
                if amount > current_balance:
                    raise ValidationError(
                        f"Insufficient funds for withdrawal. "
                        f"Required: ₹{amount}, Available: ₹{current_balance}"
                    )
                new_balance = current_balance - amount
                
                # Double-check for negative balance
                if new_balance < 0:
                    raise ValidationError(
                        f"Transaction would result in negative balance: ₹{new_balance}. "
                        f"Available: ₹{current_balance}"
                    )
            else:  # deposit
                new_balance = current_balance + amount
            
            # Update balance
            virtual_funds.balance = new_balance
            virtual_funds.save()
            
            # Update current instance
            self.refresh_from_db()
            
            return new_balance.quantize(Decimal('0.01'))

    def withdraw(self, amount):
        """Withdraw funds atomically"""
        return self.validate_and_update_balance(amount, 'withdraw')

    def deposit(self, amount):
        """Deposit funds atomically"""
        return self.validate_and_update_balance(amount, 'deposit')


# ----------------------------------------
# Transactions: Buy/Sell History
# ----------------------------------------
class Transaction(models.Model):
    TRANSACTION_TYPES = [
        ('BUY', 'Buy'),
        ('SELL', 'Sell'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='transactions')
    stock_symbol = models.CharField(max_length=20)
    transaction_type = models.CharField(max_length=4, choices=TRANSACTION_TYPES)
    price = models.DecimalField(max_digits=10, decimal_places=2)  # price per share
    quantity = models.PositiveIntegerField()
    total_amount = models.DecimalField(max_digits=15, decimal_places=2)  # price * quantity
    transaction_date = models.DateTimeField(auto_now_add=True)
    is_virtual = models.BooleanField(default=True)  # Flag to identify virtual transactions

    def save(self, *args, **kwargs):
        # Calculate total amount with proper decimal handling
        price_decimal = Decimal(str(self.price)).quantize(Decimal('0.01'))
        quantity_decimal = Decimal(str(self.quantity))
        self.total_amount = (price_decimal * quantity_decimal).quantize(Decimal('0.01'))

        if self.is_virtual:
            virtual_funds = self.user.virtual_funds
            if self.transaction_type == 'BUY':
                virtual_funds.withdraw(self.total_amount)
            else:  # SELL
                virtual_funds.deposit(self.total_amount)

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} {self.transaction_type} {self.quantity} x {self.stock_symbol} @ ₹{self.price} ({'Virtual' if self.is_virtual else 'Real'})"


# ----------------------------------------
# Optional: Price Alerts set by user
# ----------------------------------------
class PriceAlert(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='alerts')
    stock_symbol = models.CharField(max_length=20)
    target_price = models.FloatField()
    is_triggered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Alert: {self.user.username} wants {self.stock_symbol} at ₹{self.target_price}"


class FallbackStockData(models.Model):
    symbol = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100, blank=True, null=True)
    last_price = models.DecimalField(max_digits=10, decimal_places=2)
    day_high = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    day_low = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    market_cap = models.BigIntegerField(null=True, blank=True)
    pe_ratio = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    last_updated = models.DateField(auto_now=True)

    def __str__(self):
        return f"{self.symbol} (offline)"
