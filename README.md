# TelecomX – Smart Telecom Billing & Customer Management Platform

A full-stack Flask + SQLite project for telecom plans, subscriptions, usage tracking, billing, demo payments, and admin analytics.

## Features
- Customer registration, login and session-based access control
- Telecom plan catalogue and subscription management
- Daily data/voice usage recording and usage summaries
- Automated invoice generation with extra-data calculation (₹50/GB above plan allowance)
- Demo payment flow with transaction references (no real money is charged)
- Admin dashboard with customer, subscription, revenue and unpaid-invoice metrics
- Admin plan creation/activation and customer list

## Requirements
- Python 3.10+
- pip

## Run locally
```bash
# 1. Extract the ZIP and open the TelecomX folder
# 2. Create a virtual environment
python -m venv venv

# Windows
venv\\Scripts\\activate
# macOS/Linux
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the app
python app.py
```
Open http://127.0.0.1:5000

## Demo accounts
- Admin: `admin@telecomx.com` / `Admin@123`
- Customer: `customer@telecomx.com` / `Customer@123`

Change these passwords and `SECRET_KEY` before deployment. The SQLite database `telecomx.db` is created automatically on first run.

## Billing rules
- Base invoice charge = active plan price.
- Extra data charge = max(0, total recorded data − plan data allowance) × ₹50.
- One invoice per active subscription per calendar month.
- Payments are simulated for demonstration. Integrate a real provider (Razorpay/Stripe) with server-side verification before accepting real payments.

## Main routes
- `/` Home and plans
- `/register`, `/login`, `/logout`
- `/dashboard` Customer overview
- `/plans` Subscribe to a plan
- `/usage` Add and review usage
- `/billing` Generate invoices and make demo payments
- `/admin` Admin analytics
- `/admin/plans` Manage plans
- `/admin/customers` Customer list

## Project structure
```
TelecomX/
├── app.py
├── requirements.txt
├── README.md
├── telecomx.db              # created automatically at first run
├── templates/
│   ├── base.html
│   ├── home.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── plans.html
│   ├── usage.html
│   ├── billing.html
│   ├── admin.html
│   ├── admin_plans.html
│   └── admin_customers.html
└── static/
    └── style.css
```
