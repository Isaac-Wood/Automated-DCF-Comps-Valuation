"""
app.py
------
Interactive Streamlit web workstation tying together Companies House metadata,
LSE IFRS ingestion, DCF valuation, peer multiples, Plotly charts, and live
Excel workbook downloads.
"""

import streamlit as st
import plotly.graph_objects as go
from companies_house import get_company_profile
from data_loader import load_uk_financials
from dcf import compute_historical_drivers, run_dcf
from comps import get_default_peers, run_trading_comps
from excel_exporter import build_excel_workbook

# Configure wide widescreen dashboard layout
st.set_page_config(page_title="UK DCF & Trading Comps Engine", layout="wide")
st.title("UK Equity Valuation Workstation (LSE / Companies House)")


# Cache external API calls for 1 hour (3600 seconds) so slider updates run instantly
@st.cache_data(ttl=3600)
def cached_load(ticker: str):
    fin = load_uk_financials(ticker)
    ch = get_company_profile(fin["name"])
    return fin, ch


@st.cache_data(ttl=3600)
def cached_comps(target_data: dict, peers: tuple[str, ...]):
    # Tuple is used for 'peers' because lists are unhashable in Python caches
    return run_trading_comps(target_data, list(peers))


# --- SIDEBAR: TARGET TICKER & PEER SELECTION ---
with st.sidebar:
    st.header("1. Target & Peers")
    ticker_input = st.text_input("LSE Ticker (e.g., TSCO.L, AZN.L, REL.L)", value="TSCO.L")
    default_peers = ", ".join(get_default_peers(ticker_input))
    peers_input = st.text_input("LSE Peer Tickers (comma-separated)", value=default_peers)

# Fetch live LSE financial statements and Companies House statutory profile
try:
    data, ch_profile = cached_load(ticker_input)
except Exception as e:
    st.error(f"Data ingestion failed: {e}")
    st.stop()

# Anchor default forecast sliders to the company's actual historical ratios
drivers = compute_historical_drivers(data["historical"])

# --- SIDEBAR: INTERACTIVE VALUATION ASSUMPTIONS ---
with st.sidebar:
    st.header("2. DCF Assumptions")
    rev_growth = st.slider("Revenue Growth (%)", -5.0, 20.0, round(drivers["rev_growth"] * 100, 1), 0.5) / 100.0
    ebit_margin = st.slider("Target EBIT Margin (%)", 1.0, 45.0, round(drivers["ebit_margin"] * 100, 1), 0.5) / 100.0
    uk_gilt = st.slider("UK 10-Yr Gilt Yield (%)", 1.0, 8.0, 4.2, 0.1) / 100.0
    uk_erp = st.slider("UK Equity Risk Premium (%)", 3.0, 8.0, 5.2, 0.1) / 100.0
    term_g = st.slider("Terminal Growth Rate (%)", 0.5, 4.0, 2.2, 0.1) / 100.0
    exit_mult = st.slider("Exit EV/EBITDA Multiple (x)", 4.0, 20.0, 8.5, 0.5)

# Execute Peer Comps and DCF Valuation
peer_list = tuple(p.strip().upper() for p in peers_input.split(",") if p.strip())
comps_res = cached_comps(data, peer_list)
dcf_res = run_dcf(
    data=data,
    rev_growth=rev_growth,
    ebit_margin=ebit_margin,
    tax_rate=drivers["tax_rate"],
    da_pct=drivers["da_pct"],
    capex_pct=drivers["capex_pct"],
    nwc_pct=drivers["nwc_pct"],
    uk_gilt_rf=uk_gilt,
    uk_erp=uk_erp,
    terminal_growth=term_g,
    exit_ev_ebitda=exit_mult,
)

# --- HEADER & COMPANIES HOUSE STATUTORY BADGE ---
st.subheader(f"{data['name']} ({data['ticker']})")
if "error" not in ch_profile:
    st.caption(
        f"Companies House No: **{ch_profile['company_number']}** | "
        f"Status: **{ch_profile['status'].upper()}** | "
        f"Incorporated: **{ch_profile['incorporated_on']}** | "
        f"SIC: **{', '.join(ch_profile['sic_codes'])}**"
    )

# --- TOP KPI METRIC CARDS ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Live LSE Share Price", f"{data['price_gbx']:.1f}p (£{data['price_gbp']:.2f})")
c2.metric(
    "DCF Price (Gordon Growth)",
    f"{dcf_res['price_gordon_gbx']:.1f}p",
    f"{((dcf_res['price_gordon_gbx'] / data['price_gbx']) - 1) * 100:+.1f}%",
)
c3.metric(
    "DCF Price (Exit Multiple)",
    f"{dcf_res['price_multiple_gbx']:.1f}p",
    f"{((dcf_res['price_multiple_gbx'] / data['price_gbx']) - 1) * 100:+.1f}%",
)
c4.metric("Calculated WACC", f"{dcf_res['wacc']:.2%}")

# --- VISUALISATION ROW: WATERFALL BRIDGE & FOOTBALL FIELD ---
col_left, col_right = st.columns(2)

with col_left:
    st.markdown("**Enterprise Value to Equity Value Bridge (£m)**")
    # Waterfall chart showing how PV of cash flows + Terminal Value builds EV,
    # and how subtracting Debt + adding Cash arrives at shareholder Equity Value.
    fig_wf = go.Figure(go.Waterfall(
        orientation="v",
        measure=["relative", "relative", "total", "relative", "relative", "total"],
        x=["PV of 5Y UFCF", "PV of Terminal Val", "Enterprise Value", "Less: Total Debt", "Plus: Cash", "Equity Value"],
        y=[
            dcf_res["sum_pv_ufcf"] / 1e6,
            dcf_res["pv_tv_gordon"] / 1e6,
            0,  # 'total' bars calculate cumulative height automatically
            -data["debt_gbp"] / 1e6,
            data["cash_gbp"] / 1e6,
            0,
        ],
    ))
    fig_wf.update_layout(height=380, margin=dict(t=20, b=20))
    st.plotly_chart(fig_wf, use_container_width=True)

with col_right:
    st.markdown("**Valuation Football Field (Implied Share Price in Pence)**")
    ebitda_25, ebitda_50, ebitda_75 = comps_res["ebitda_implied_gbx"]
    pe_25, pe_50, pe_75 = comps_res["pe_implied_gbx"]
    g_p = dcf_res["price_gordon_gbx"]
    m_p = dcf_res["price_multiple_gbx"]

    # Floating horizontal bar chart comparing valuation ranges across 4 methodologies
    methods = ["Comps: P/E", "Comps: EV/EBITDA", "DCF: Exit Multiple", "DCF: Gordon Growth"]
    lows = [pe_25, ebitda_25, m_p * 0.92, g_p * 0.92]
    highs = [pe_75, ebitda_75, m_p * 1.08, g_p * 1.08]

    fig_ff = go.Figure()
    for m, lo, hi in zip(methods, lows, highs):
        # 'base' sets the starting X coordinate of each bar; 'x' sets the bar width (hi - lo)
        fig_ff.add_trace(go.Bar(
            y=[m], x=[max(hi - lo, 1.0)], base=[lo], orientation="h", name=m, showlegend=False
        ))
    # Vertical reference line showing where the stock currently trades on the LSE
    fig_ff.add_vline(x=data["price_gbx"], line_dash="dash", line_color="red", annotation_text="Current Price")
    fig_ff.update_layout(height=380, margin=dict(t=20, b=20), xaxis_title="Share Price (GBp / pence)")
    st.plotly_chart(fig_ff, use_container_width=True)

# --- DETAILED DATA TABS ---
tab1, tab2, tab3 = st.tabs(["WACC vs. Growth Sensitivity (p)", "5-Year UFCF Forecast (£m)", "LSE Peer Multiples"])
with tab1:
    st.dataframe(dcf_res["sensitivity_gbx"].style.format("{:.1f}p"), use_container_width=True)
with tab2:
    disp_fc = dcf_res["forecast"].copy()
    for col in disp_fc.columns[1:]:
        disp_fc[col] = disp_fc[col] / 1e6
    st.dataframe(disp_fc.style.format({c: "£{:,.1f}" for c in disp_fc.columns[1:]}), use_container_width=True)
with tab3:
    st.dataframe(comps_res["peers_table"], use_container_width=True)

# --- ONE-CLICK LIVE EXCEL MODEL DOWNLOAD ---
assumptions_dict = {
    "rev_growth": rev_growth,
    "ebit_margin": ebit_margin,
    "tax_rate": drivers["tax_rate"],
    "da_pct": drivers["da_pct"],
    "capex_pct": drivers["capex_pct"],
    "nwc_pct": drivers["nwc_pct"],
    "terminal_growth": term_g,
}
xlsx_bytes = build_excel_workbook(data, ch_profile, dcf_res, comps_res, assumptions_dict)
st.download_button(
    label="Download Formula-Driven Excel Model (.xlsx)",
    data=xlsx_bytes,
    file_name=f"{data['ticker'].replace('.L', '')}_DCF_Comps_Model.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)