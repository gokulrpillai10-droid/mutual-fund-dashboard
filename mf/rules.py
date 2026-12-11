"""Pipeline constants the Data notes text quotes. The app never imports pipeline code (src/); these copies are
pinned to src/metrics.py by tests/test_rules.py, which parses that file as text and fails if they drift."""
SPIKE = 0.20        # R1: one-day move above this is a spike candidate
BREAK = 0.15        # R2: one-day fall above this that does not reverse is a break
TRADING_DAYS = 250  # volatility annualisation: sqrt(TRADING_DAYS)
