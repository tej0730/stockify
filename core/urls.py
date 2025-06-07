from django.urls import path
from . import views

urlpatterns = [
    path('', views.index_view, name='index'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('explore-stocks/', views.explore_stocks_view, name='explore_stocks'),
    path('watchlist/', views.watchlist_view, name='watchlist'),
    path('watchlist/add/', views.add_to_watchlist, name='add_to_watchlist'),
    path('watchlist/remove/', views.remove_from_watchlist, name='remove_from_watchlist'),
    path('portfolio/', views.portfolio_view, name='portfolio'),
    path('export/portfolio/excel/', views.export_portfolio_excel, name='export_portfolio_excel'),
    path('export/portfolio/pdf/', views.export_portfolio_pdf, name='export_portfolio_pdf'),
    path('trade/', views.trade_stock, name='trade_stock'),
    path('transactions/', views.transaction_history, name='transaction_history'),
    path('add-funds/', views.add_virtual_funds, name='add_virtual_funds'),
    path('initialize-funds/', views.initialize_virtual_funds, name='initialize_virtual_funds'),
    path('api/search/', views.search_stocks_api, name='search_stocks_api'),
    # path('advanced-search/', views.advanced_search_view, name='advanced_search'),  # Advanced search temporarily disabled
    path('seasonal-analysis/<str:symbol>/', views.seasonal_analysis_view, name='seasonal_analysis'),
    path('technical-analysis/<str:symbol>/', views.technical_analysis_view, name='technical_analysis'),
    path('fundamental-analysis/<str:symbol>/', views.fundamental_analysis_view, name='fundamental_analysis'),
    path('stock/<str:symbol>/', views.stock_detail_view, name='stock_detail'),
]
