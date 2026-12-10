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

def run_dcf(
    data: dict,
    rev_growth: float,
    ebit_margin: float,
    tax_rate: float = 0.25,
    da_pct: float = 0.03,
    capex_pct: float = 0.035,
    nwc_pct: float = 0.005,
    uk_guilt_rf: float = 0.042,
    uk_erp: float = 0.052,
    terminal_growth: float= 0.022,
    exit_ev_ebitda: float = 8.5
    ) -> dict:
    #5 year ulevered DCF valuation 
    hist = data["historical"]
    base_rev = float(hist["Revenue"].iloc[-1])

    """"
    Weighted average cost of capital == WACC
    Capital asset pricing model (CAPM):
    Cost of equity = risk free gilt rate + Beta * ERP
    """
    cost_of_equity = uk_guilt_rf + data["beat"] * uk_erp

    #Pre tax cost of debt == intrest expence / total debt
    latest_intrest = float(hist["Intrest_expense"].iloc[-1])
    pre_tax_rd = (latest_intrest / data["debt_gbp"]) if data["debt_gbp"] > 0 else uk_guilt_rf + 0.015
    pre_tax_rd = float(np.clip(pre_tax_rd, 0.02, 0.12))

    #Intrest payments are tax-deductiable, creating a coprate tax shild: Rd*(1-t)
    after_tax_rd = pre_tax_rd * (1.0 - tax_rate)

    #Capital strucutre weights based on market value of qeiuty and book value of debt
    total_cap = data["market_cap_gbp"] + data["debt_gbp"]
    w_e = data["market_cap_gbp"] / total_cap
    w_d = data["debt_gbp"] / total_cap
    wacc = (w_e * cost_of_equity) + (w_d * after_tax_rd)

    #If WACC <= g: BAD STUFF HAPPENS --> NOT GOOD
    if wacc <= terminal_growth:
        raise ValueError(f"WACC ({wacc:.2%}) must exceed terminal growth ({terminal_growth:.2%}).")

    #5 year unlevered free cash flow (UFCF) projection
    rows = []
    rev = base_rev
    for yr in range(1, 6):
        rev = rev * (1.0 + rev_growth)
        ebit = rev * ebit_margin
        nopat = ebit * (1.0 - tax_rate) #Net operating profit after tax
        da = rev * da_pct # Non-cash deprecation & amortisatoin
        ebitda = ebit + da
        capex = rev * capex_pct #capex reinvestment
        dnwc = rev * nwc_pct #incremental net working capital

        #Core UFCF identity: NOPAT + D&A - CapEx - Change in NWC
        ufcf = nopat + da - capex_pct - dnwc

        #discount value
        pv_ufcf = ufcf / ((1.0 + wacc) ** yr) 

        rows.append({
            "Year": f"Year {yr}",
            "Revenue": rev,
            "EBIT": ebit,
            "NOPAT": nopat,
            "DA": da,
            "EBITDA": ebitda,
            "CapEx": capex,
            "Change_NWC": dnwc,
            "UFCF": ufcf,
            "PV_UFCF": pv_ufcf,
        })

        forecast_df = pd.DataFrame(rows)
        sum_pv_ufcf = float(forecast_df["PV_UFCF"].sum())
        yr5_ufcf = float(forecast_df["UFCF"].iloc[-1])
        yr5_ebitda = float(forecast_df["EBITDA"].iloc[-1])

        #Terminal value beyond year 5
        # Method A: Gordon Growth (Perpetuity) -> assumes cash flows grow at 'g' forever
        tv_gordon = (yr5_ufcf * (1.0 + terminal_growth)) / (wacc - terminal_growth)
        pv_tv_gordon = tv_gordon / ((1.0 + wacc) **5)

        # Method B: Exit Multiple -> assumes business is valued at peer EV/EBITDA in Year 5
        tv_multiple = yr5_ebitda * exit_ev_ebitda
        pv_tv_multiple = tv_multiple / ((1.0 + wacc) **5)

        #Enterpirse value to equity value bridge
        def bridge_to_price(ev: float) -> tuple[float, float]:
            #Subtract debt and minoirty clains; add back cash on the balacne sheet
            eq_val = ev - data["debt_gbp"] - data["minority_intrest_gbp"] + data["cash_gbp"]

            price_gbp = max(eq_val / data["diluted_shares"], 0.0)
            return eq_val, price_gbp

        ev_gordon = sum_pv_ufcf + pv_tv_gordon
        eq_gordon, price_gordon_gbp = bridge_to_price(ev_gordon)

        ev_multiple = sum_pv_ufcf + pv_tv_gordon
        eq_multiple, price_multiple_gbp = bridge_to_price(ev_multiple)

        #5x5 WACC Vs Terminal growth sensitivity matrix
        # Test WACC across +/- 1.0% (0.5% steps) and Terminal Growth across +/- 0.5% (0.25% steps)
        wacc_axis = [wacc + d for d in (-0.01, -0.005, 0.0, 0.005, 0.01)]
        g_axis = [terminal_growth + d for d in (-0.005, -0.0025, 0.0, 0.0025, 0.005)]
        sens_matrix = np.zeros((5, 5))

        for i, w in enumerate(wacc_axis):
            for j, g in enumerate(g_axis):
                if w <= g:
                    sens_matrix[i, j] = np.nan
                else:
                    pv_flows = sum(u / ((1.0 + w) ** (t+1)) for t, u in enumerate(forecast_df["UFCF"]))
                    tv = (yr5_ufcf * (1.0 + g)) / (w-g)
                    ev_cell = pv_flows + tv / ((1.0 + w) ** 5)
                    _, p_gbp = bridge_to_price(ev_cell)
                    sens_matrix[i, j] = p_gbp * 100.0  # Express sensitivity table in pence (GBp)

        sens_df = pd.DataFrame(
        sens_matrix,
        index=[f"WACC {w:.2%}" for w in wacc_axis],
        columns=[f"g {g:.2%}" for g in g_axis],
    )

    return {
        "wacc": wacc,
        "cost_of_equity": cost_of_equity,
        "after_tax_rd": after_tax_rd,
        "forecast": forecast_df,
        "sum_pv_ufcf": sum_pv_ufcf,
        "tv_gordon": tv_gordon,
        "pv_tv_gordon": pv_tv_gordon,
        "ev_gordon": ev_gordon,
        "eq_gordon": eq_gordon,
        "price_gordon_gbp": price_gordon_gbp,
        "price_gordon_gbx": price_gordon_gbp * 100.0,
        "ev_multiple": ev_multiple,
        "eq_multiple": eq_multiple,
        "price_multiple_gbp": price_multiple_gbp,
        "price_multiple_gbx": price_multiple_gbp * 100.0,
        "sensitivity_gbx": sens_df,
    }