"""Central configuration and financial modeling assumptions."""

from __future__ import annotations

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "outputs"
VIZ_DIR = BASE_DIR / "visualizations"
SQL_DIR = BASE_DIR / "sql"
ORACLE_EPM_DIR = BASE_DIR / "oracle_epm"

RANDOM_SEED = 42
START_DATE = "2020-01-01"
END_DATE = "2024-12-31"
CHURN_TRAINING_CUTOFF = "2024-06-30"
N_CUSTOMERS = 5000

# Segment hierarchy and Oracle Entity mapping
SEGMENTS = ["Enterprise", "Mid-Market", "Small Business", "Startup"]
SEGMENT_WEIGHTS = [0.12, 0.26, 0.38, 0.24]

PLAN_PRICES = {
    "Basic": 49.0,
    "Professional": 149.0,
    "Business": 399.0,
    "Enterprise": 1299.0,
}

# Realistic segment -> plan mix (correlated, unlike uniform independence)
SEGMENT_PLAN_WEIGHTS = {
    "Enterprise": {"Basic": 0.00, "Professional": 0.05, "Business": 0.35, "Enterprise": 0.60},
    "Mid-Market": {"Basic": 0.03, "Professional": 0.25, "Business": 0.50, "Enterprise": 0.22},
    "Small Business": {"Basic": 0.30, "Professional": 0.45, "Business": 0.22, "Enterprise": 0.03},
    "Startup": {"Basic": 0.55, "Professional": 0.35, "Business": 0.10, "Enterprise": 0.00},
}

SEGMENT_CONTRACT_WEIGHTS = {
    "Enterprise": ([1, 12, 24, 36], [0.05, 0.35, 0.35, 0.25]),
    "Mid-Market": ([1, 12, 24, 36], [0.15, 0.50, 0.25, 0.10]),
    "Small Business": ([1, 12, 24, 36], [0.35, 0.48, 0.13, 0.04]),
    "Startup": ([1, 12, 24, 36], [0.55, 0.38, 0.06, 0.01]),
}

# Segment-differentiated CAC ($) based on B2B SaaS GTM motions (Enterprise field sales vs PLG)
SEGMENT_CAC = {
    "Enterprise": 3600.0,
    "Mid-Market": 1450.0,
    "Small Business": 520.0,
    "Startup": 240.0,
}

# Realistic unit COGS drivers
HOSTING_BASE_PER_ACCOUNT = {
    "Basic": 5.5,
    "Professional": 13.5,
    "Business": 28.0,
    "Enterprise": 78.0,
}
HOSTING_PER_SEAT = 0.35
HOSTING_USAGE_FACTOR = 0.08  # $ per usage point
SUPPORT_COST_PER_TICKET = 21.00

PAYMENT_METHODS = ["Credit Card", "ACH", "Wire Transfer", "Invoice Net-30"]
SEGMENT_PAYMENT_WEIGHTS = {
    "Enterprise": [0.12, 0.28, 0.35, 0.25],
    "Mid-Market": [0.32, 0.36, 0.18, 0.14],
    "Small Business": [0.62, 0.26, 0.06, 0.06],
    "Startup": [0.76, 0.18, 0.02, 0.04],
}

# Payment fee schedule (% of gross collected + fixed cents) and initial failure probabilities
PAYMENT_FEE_PCT = {
    "Credit Card": 0.029,
    "ACH": 0.008,
    "Wire Transfer": 0.003,
    "Invoice Net-30": 0.005,
}
PAYMENT_FIXED_FEE = {
    "Credit Card": 0.30,
    "ACH": 1.25,
    "Wire Transfer": 15.00,
    "Invoice Net-30": 5.00,
}
PAYMENT_FAIL_BASE = {
    "Credit Card": 0.048,
    "ACH": 0.022,
    "Wire Transfer": 0.008,
    "Invoice Net-30": 0.032,
}

COUNTRIES = ["USA", "Canada", "UK", "Germany", "France", "Australia", "Singapore"]
COUNTRY_WEIGHTS = [0.42, 0.10, 0.15, 0.10, 0.07, 0.08, 0.08]
COUNTRY_TO_ENTITY = {
    "USA": "NA_US_01",
    "Canada": "NA_CA_02",
    "UK": "EMEA_UK_03",
    "Germany": "EMEA_DE_04",
    "France": "EMEA_FR_05",
    "Australia": "APAC_AU_06",
    "Singapore": "APAC_SG_07",
}
ENTITY_TO_REGION = {
    "NA_US_01": "North America",
    "NA_CA_02": "North America",
    "EMEA_UK_03": "EMEA",
    "EMEA_DE_04": "EMEA",
    "EMEA_FR_05": "EMEA",
    "APAC_AU_06": "APAC",
    "APAC_SG_07": "APAC",
}

INDUSTRIES = [
    "FinTech & Financial Services",
    "Technology & SaaS",
    "Healthcare & Life Sciences",
    "E-Commerce & Retail",
    "Manufacturing & Supply Chain",
    "Professional Services",
    "Education",
    "Real Estate & PropTech",
]
INDUSTRY_WEIGHTS = [0.20, 0.24, 0.14, 0.13, 0.10, 0.08, 0.06, 0.05]

# Oracle Fusion ERP / Essbase Chart of Accounts mapping
GL_ACCOUNTS = {
    "40100": "Gross Subscription & New ARR Revenue",
    "40200": "Expansion & Seat Upgrade Revenue",
    "40300": "Billing Leakage / Contraction & Write-Offs",
    "40000": "Net Recognized Revenue",
    "51100": "COGS - Cloud Infrastructure & Hosting",
    "51200": "COGS - Customer Support Operations",
    "51300": "COGS - Payment Gateway & Bank Fees",
    "51000": "Total Cost of Goods Sold (COGS)",
    "49000": "Gross Profit",
    "61100": "OpEx - Customer Acquisition (S&M / CAC)",
    "70000": "Operating Contribution Margin",
}
