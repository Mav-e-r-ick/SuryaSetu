"""
Backtests.

  feeder_forecast  day-ahead forecast backtest on a REAL feeder (the 38 Mathura homes as a virtual DT meter); the
                   former module suryasetu/backtest.py, re-exported here so `from suryasetu.backtest import backtest`
                   keeps working
  runner           WP5: a 12-month backtest of one Business mall under the official tariff (plan, re-plan, simulate,
                   bill), baseline and managed twins sharing every random draw
  mv               WP5: measurement and verification of that year (IPMVP Option C style), ledger and CO2
  report           WP5: the M&V report and charts
"""
from .feeder_forecast import Q, _feat, backtest  # noqa: F401
