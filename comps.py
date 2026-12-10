"""
Pulls live financials for London Stock Exchange (.L) sector peers, computes
EV/Revenue, EV/EBITDA, and P/E multiples, filters out negative-earnings
distortions, and calculates implied share price ranges using peer medians.
"""

import numpy as np
import pandas as pd
from data_loader import load_uk_Financials

#Pre config FTSE sector groups for benchmarking
SECTOR_PEERS = {
    "TSCO.L": ["SBRY.L", "MKS.L", "OCDO.L"],  # UK Food Retail
    "SBRY.L": ["TSCO.L", "MKS.L", "OCDO.L"],
    "AZN.L": ["GSK.L", "HLN.L", "SN.L"],      # UK Pharmaceuticals & Healthcare
    "GSK.L": ["AZN.L", "HLN.L", "SN.L"],
    "ULVR.L": ["RKT.L", "DGE.L", "ABF.L"],    # UK Consumer Staples
    "REL.L": ["INF.L", "PSON.L", "WPP.L"],    # UK Media & Data Analytics
}

def get_defult_peers(ticker: str) -> list[str]:
    #Return a list of LSE peer tickers for a given target ticker
    clean = ticker.upper().strip()
    if not clean.endswith(".L"):
        clean += ".L"
    return SECTOR_PEERS.get(clean, ["TSCO.L", "SBRY.L", "MKS.L"])

def run_trading_comps(target_data: dict, peer_tickers: list[str]) -> dict:
    #Caculat trading muliples across LSE peers and apply 25th, 50th and 75th percenile muliples 
    records = []
    for ticker in peer_tickers:
        try:
            #Using data_loader
            p = load_uk_Financials(ticker)
            hist = p["historical"]

            #Enterpise value = market cap + total debt + minoirty intrest - cash
            ev = p["market_cap_gbp"] + p["debt_gbp"] + p["minority_intrest_gbp"] - p["cash_gbp"]
            rev = float(hist["Revenue"].iloc[-1])
            ebitda = float(hist["EBITDA"].iloc[-1])
            net_inc = float(hist["Net_Income"].iloc[-1])

            records.append({
                "Ticker": p["ticker"],
                "Company": p["name"],
                "Price (p)": p["price_gbx"],
                "Market Cap (£m)": p["market_cap_gbp"] / 1e6,
                "EV (£m)": ev / 1e6,
                "EV/Revenue": ev / rev if rev > 0 else np.nan,
                # Exclude negative EBITDA or Net Income (np.nan) so loss-making peers
                # do not skew the sector's valuation multiples downward.
                "EV/EBITDA": ev / ebitda if ebitda > 0 else np.nan,
                "P/E": p["market_cap_gbp"] / net_inc if net_inc > 0 else np.nan,
            })
        except Exception:
            #Skip a peer if an API request fails without breaking the full table
            continue

        comps_df = pd.DataFrame(records)
    target_hist = target_data["historical"]
    target_ebitda = float(target_hist["EBITDA"].iloc[-1])
    target_ni = float(target_hist["Net_Income"].iloc[-1])
    net_debt = target_data["debt_gbp"] + target_data["minority_interest_gbp"] - target_data["cash_gbp"]
    shares = target_data["diluted_shares"]

    def implied_range_ebitda() -> tuple[float, float, float]:
        """Implied share price (p) at 25th, Median, and 75th percentile EV/EBITDA."""
        if comps_df.empty or comps_df["EV/EBITDA"].dropna().empty or target_ebitda <= 0:
            return (0.0, 0.0, 0.0)
        p25, p50, p75 = np.nanpercentile(comps_df["EV/EBITDA"], [25, 50, 75])
        # Implied EV = Multiple * Target EBITDA -> subtract Net Debt -> divide by shares -> * 100p
        return tuple(max(((m * target_ebitda) - net_debt) / shares * 100.0, 0.0) for m in (p25, p50, p75))

    def implied_range_pe() -> tuple[float, float, float]:
        """Implied share price (p) at 25th, Median, and 75th percentile P/E."""
        if comps_df.empty or comps_df["P/E"].dropna().empty or target_ni <= 0:
            return (0.0, 0.0, 0.0)
        p25, p50, p75 = np.nanpercentile(comps_df["P/E"], [25, 50, 75])
        # P/E values Equity directly (no Net Debt adjustment required)
        return tuple(max((m * target_ni) / shares * 100.0, 0.0) for m in (p25, p50, p75))

    return {
        "peers_table": comps_df,
        "ebitda_implied_gbx": implied_range_ebitda(),
        "pe_implied_gbx": implied_range_pe(),
    }