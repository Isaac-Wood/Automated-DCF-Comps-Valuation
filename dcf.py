""""
Unlevered Free Cash Flow (UFCF) == Excludes intrest expances beacuse it measure cash avialble to both debt and quiety shareholders
WACC == Blens cost of Eqiuty (10 year Gilt yeeild) and the after tax cost of Debt
"""

import numpy as np
import pandas as pd

def compute_historical_drivers(hist: pd.DataFrame) -> dict:
    #Caculate histoircal ooperating averages from cleaned Finincancel statmentes to serve as defult starting sliders in model

    #year-on-year % growth in revenue
    rev_growth = hist["Revenue"].pct_change().dropna().mean()

    #Operating profit margin == EBIT/Revenue
    ebit_margin = (hist["EBIT"] / hist["Revenue"]).mean()

    #Non-Cash depreciation & capital expenditure intensity as a % of renveu
    da_pct = (hist["DA"] / hist["Revenue"]).mean()
    capex_pct = (hist["CapEx"] / hist["Revenue"]).mean()

    #Effective tax rate: filter out one off taxs outside of 5%-45%, falling back to 25% main coporation tax is historical taxes are noise
    valid_tax = (hist["Tax_Provision"] / hist["Pretax_Income"]).replace([np.inf, -np.inf], np.nan).dropna()
    valid_tax = valid_tax[(valid_tax > 0.05) & (valid_tax < 0.45)]
    eff_tax = float(valid_tax.mean()) if not valid_tax.empty else 0.25

    #Working captial investment as % of revnue
    nwc_pct = (hist["Change_NWC"] / hist["Revenue"]).mean()

    return{
        #clit extreme hisotical growth outliers so defult foracsat assumptions stay reasonable
        "rev_growth": float(np.clip(rev_growth, -0.05, 0.20)),
        "ebit_margin": float(ebit_margin),
        "tax_rate": eff_tax,
        "da_pct": float(da_pct),
        "capex_pct": float(capex_pct),
        "nwc_pct": float(nwc_pct)
    }
