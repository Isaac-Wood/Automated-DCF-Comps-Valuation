# Automated verification tests for currency scaling and converstions
#python -m pytest tests\test_data_loader.py -q

import pytest
from data_loader import load_uk_Financials

def test_tesco_currency_and_balance_sheet():
    #Pull live data for Tesco PLC (LSE: TSCO)
    data = load_uk_Financials("TSCO.L")

    #Verify pence-to-pounds scaling
    assert 0.50 < data["price_gbp"] < 50.0
    assert data["price_gbp"] == pytest.approx(data["price_gbx"] / 100, rel=1e-4)

    #Verify CapEx is non-negative
    assert (data["historical"]["CapEx"] >= 0).all()

    #Verify Assets == Liabilites + Equity
    assets = data["balanceSheet_check"]["assets"]
    liab_eq = data["balanceSheet_check"]["liab_plus_eq"]
    assert pytest.approx(assets, rel=0.02) == liab_eq #Allow for 2% tolerance for rounding differences 