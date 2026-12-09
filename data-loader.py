# Normalises GBp and foreign currency into GBP

import pandas as pd
import yfinance as yf

def safe_extract(df: pd.DataFrame, keys: list[str], defult: float = 0.0) -> pd.Series:
    #Return first matching financial statment
    for key in keys:
        if key in df.index:
            return df.loc[key].fillna(defult).astype(float)
    return pd.Series(defult, index=df.columns, dtype=float)

def get_fix_to_gdp (currency: str) -> float:
    #Fetch live spot FX rate to convert into GBP
    if not currency or currency.upper() == "GBP":
        return 1.0
    pair = f"{currency.upper()}GBP=X"
    fx_info = yf.Ticker(pair).info
    rate = fx_info.get("regularMarketPrice") or fx_info.get("previousClose")
    if not rate:
        raise ValueError(f"Could not fetch live FX rate for {pair}")
    return float(rate)

def load_uk_Financials(ticker_symbol: str) -> dict:
    #Load and normalise LSE market data and 3-5 years of IFRS statements into GBP
    symbol = ticker_symbol.upper().strip()
    if not symbol.endswith(".L"):
        symbol += ".L"

    ticker = yf.Ticker(symbol)
    info = ticker.info

    #Sort statements cronologically
    income = ticker.income_stmt.iloc[:, ::-1]
    balanceSheet = ticker.balance_sheet.iloc[:, ::-1]
    cashflow = ticker.cash_flow.iloc[:, ::-1]

    if income.empty or balanceSheet.empty or cashflow.empty:
        raise ValueError(f"Incompete finacial statements returned for {symbol}")

    #Normalise GBp to GBP
    quote_ccy = info.get("currency", "GBP")
    raw_price = info.get("currentPrice") or info.get("previousClose")
    if not raw_price:
        raise ValueError(f"No share price available for {symbol}")
    price_gpb = float(raw_price) / 100.0 if quote_ccy == "GBp" else float(raw_price)

    #convert non-GBP
    stmt_ccy = info.get("financialCurrency", "GBP")
    fx_rate = get_fix_to_gdp(stmt_ccy)
    income, balanceSheet, cashflow = income * fx_rate, balanceSheet * fx_rate, cashflow *fx_rate

    years = [str(col.year) for col in income.columns]
    hist = pd.DataFrame(index=years)
    hist["Revenue"] = safe_extract(income, ["Total Revenue", "Operating Revenue"]).values
    hist["EBIT"] = safe_extract(income, ["Operating Income", "EBIT"]).values
    hist["EBITDA"] = safe_extract(income, ["EBITDA", "Normalized EBITDA"]).values
    hist["Interest_Expense"] = safe_extract(income, ["Interest Expense", "Interest Expense Non Operating"]).abs().values
    hist["Pretax_Income"] = safe_extract(income, ["Pretax Income"]).values
    hist["Tax_Provision"] = safe_extract(income, ["Tax Provision"]).values
    hist["Net_Income"] = safe_extract(income, ["Net Income", "Net Income Common Stockholders"]).values
    hist["DA"] = safe_extract(cashflow, ["Depreciation And Amortization", "Depreciation Amortization Depletion"]).abs().values
    hist["CapEx"] = safe_extract(cashflow, ["Capital Expenditure", "Purchase Of PPE"]).abs().values
    hist["Change_NWC"] = safe_extract(cashflow, ["Change In Working Capital", "Change In Other Working Capital"]).values

    #balance sheet snapshot (Latest fiscal year)
    latest_cash = float(safe_extract(balanceSheet, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]).iloc[-1])
    latest_debt = float(safe_extract(balanceSheet, ["Total Debt"]).iloc[-1])
    minority_int = float(safe_extract(balanceSheet ["minority Intrest"]).iloc[-1])
    total_assets = safe_extract(balanceSheet, ["Total Assets"]).values
    total_liab_eq = (
        safe_extract(balanceSheet, ["Total Liabilites Net Minoirty Intrest"].values)
        + safe_extract(balanceSheet, ["Stockholders Equity", "Total Equity Gross Minoirty Intrest"]).values
    )

    diluted_shares = float(safe_extract(income, ["Diluted Average Shares", "Basic Average Shares"]).iloc[-1])
    if diluted_shares <= 0:
        diluted_shares = float(info.get("sharesOutstanding", 0))

    market_cap_gbp = price_gpb * diluted_shares

    return{
        "ticker": symbol,
        "name": info.get("LongName", symbol),
        "sector": info.get("Sector", "Unkown"),
        "stmt_currency_origional": stmt_ccy,
        "fx_to_gbp": fx_rate,
        "price_gbp": price_gpb,
        "price_gbx": price_gpb * 100,
        "beta": float(info.get("beta") or 1.0),
        "diluted_shares": diluted_shares,
        "market_cap_gbp": market_cap_gbp,
        "cash_gbp": latest_cash,
        "debt_gbp": latest_debt,
        "minority_intrest_gbp": minority_int,
        "hisorical": hist,
        "bs_check": {"assets": total_assets, "liab_plus_eq": total_liab_eq}
    }