# Stockify

A virtual stock portfolio manager for Indian (NSE) stocks, built with Django. Users practise trading with virtual funds, so no real money is involved.

Built by Tej Doshi as a six-month academic project at Gujarat University.

## Screenshots

Demo account with virtual funds.

| Dashboard | Portfolio |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Portfolio](docs/screenshots/portfolio.png) |

| Stock details | Technical analysis |
|---|---|
| ![Stock details](docs/screenshots/stock.png) | ![Technical analysis](docs/screenshots/technical.png) |

## Features

- **Accounts:** sign up, log in, and start with a virtual balance of ₹10 lakh
- **Stock discovery:** search with suggestions, or browse by sector and company group
- **Virtual trading:** buy and sell orders with a full transaction history
- **Portfolio:** holdings, average buy price, and profit and loss
- **Watchlist:** follow stocks of interest
- **Analysis:** seasonal trends, fundamentals, and technical indicators including moving averages, RSI and Bollinger Bands
- **Export:** download the portfolio as Excel or PDF
- **Fallback data:** stored prices are used when the live data source is unavailable

## Tech stack

| Area | Tools |
|---|---|
| Backend | Python, Django |
| Database | SQLite |
| Market data | yfinance (Yahoo Finance) |
| Analysis | pandas, NumPy, Matplotlib, seaborn |
| Export | openpyxl, pdfkit |
| Cache | In-memory by default, Redis optional |

## Getting started

Requires Python 3.10 or later.

```bash
git clone https://github.com/tej0730/stockify.git
cd stockify
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Then open http://127.0.0.1:8000.

Optional steps:

```bash
python manage.py load_nifty_csv        # load the bundled sample stock data
python manage.py load_fallback_data    # fetch fallback prices (needs internet)
python manage.py createsuperuser       # create an admin login
```

PDF export needs [wkhtmltopdf](https://wkhtmltopdf.org/). Its path is set for Windows in `core/views.py`; change it there if yours is installed elsewhere.

## Configuration

All environment variables are optional for local development.

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Secret key. If unset, a temporary one is generated on each start. |
| `DJANGO_DEBUG` | `1` (default) for development, `0` to turn debug off. |
| `REDIS_URL` | For example `redis://127.0.0.1:6379/1`. If unset, the in-memory cache is used. |

## Project structure

```
core/                  Main app: models, views, templates and analysis helpers
core/management/       Commands for loading and updating stock data
core/data/             Sample stock data
stockify/              Project settings and URLs
manage.py
```

## Known limitations

- yfinance can be rate limited or time out
- Prices update on page refresh, not continuously
- Only NSE stocks are supported

## Disclaimer

For learning only. This is not financial advice.
