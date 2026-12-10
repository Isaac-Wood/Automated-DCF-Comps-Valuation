#python -m pytest tests\test_dcf.py -q
import pandas as pd
import pytest
from dcf import run_dcf

def _mock_company():
    hist = pd.DataFrame({
        "Revenue": [1000.0, 1050.0, 1100.0],
        "EBIT": [100.0, 105.0, 110.0],
        "EBITDA": [130.0, 136.5, 143.0],
        "Interest_Expense": [10.0, 10.0, 10.0],
        "Pretax_Income": [90.0, 95.0, 100.0],
        "Tax_Provision": [22.5, 23.75, 25.0],
        "Net_Income": [67.5, 71.25, 75.0],
        "DA": [30.0, 31.5, 33.0],
        "CapEx": [35.0, 36.75, 38.5],
        "Change_NWC": [5.0, 5.25, 5.5],
    }, index=["2023", "2024", "2025"])
    return {
        "beta": 1.0,
        "diluted_shares": 100.0,
        "market_cap_gbp": 800.0,
        "cash_gbp": 100.0,
        "debt_gbp": 200.0,
        "minority_interest_gbp": 0.0,
        "historical": hist,
    }

def test_higher_gilt_rate_lowers_valuation():
    """Economic rule: Higher risk-free interest rates increase WACC and lower present value."""
    mock = _mock_company()
    low_rate = run_dcf(mock, rev_growth=0.04, ebit_margin=0.10, uk_gilt_rf=0.035)
    high_rate = run_dcf(mock, rev_growth=0.04, ebit_margin=0.10, uk_gilt_rf=0.055)
    assert low_rate["price_gordon_gbp"] > high_rate["price_gordon_gbp"]


def test_wacc_below_growth_raises_error():
    """Mathematical guardrail: Gordon Growth must reject perpetual growth >= discount rate."""
    mock = _mock_company()
    with pytest.raises(ValueError):
        run_dcf(mock, rev_growth=0.04, ebit_margin=0.10, uk_gilt_rf=0.01, uk_erp=0.01, terminal_growth=0.05)