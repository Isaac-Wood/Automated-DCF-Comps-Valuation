import io
import openpyxl
from openpyxl.styles import Font, PatternFill

#Standard financial modelling colour pallete
BLUE_INPUT = Font(name="Calibri", size=11, color="0000FF")     # Hardcoded constants/assumptions
BLACK_FORMULA = Font(name="Calibri", size=11, color="000000")  # Formulas referencing same sheet
GREEN_LINK = Font(name="Calibri", size=11, color="008000")     # Formulas linking to another tab
BOLD_HEADER = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")

def build_excel_workbook(data: dict, ch_profile: dict, dcf_res: dict, comps_res: dict, assumptions: dict) -> bytes:
    """
    Assemble a 4-worksheet Excel workbook and return raw bytes for download.
    """
    wb = openpyxl.Workbook()

    # =========================================================================
    # TAB 1: EXECUTIVE SUMMARY
    # =========================================================================
    ws_sum = wb.active
    ws_sum.title = "Executive Summary"
    ws_sum["A1"] = f"{data['name']} ({data['ticker']}) — Valuation Summary"
    ws_sum["A1"].font = Font(name="Calibri", size=14, bold=True)

    # Row coordinates: B3=CH Number, B4=Status, B5=Live Price, B6=DCF Price, B7=Upside %
    meta_rows = [
        ("Companies House Number", ch_profile.get("company_number", "N/A")),
        ("Statutory Status", ch_profile.get("status", "N/A")),
        ("Current LSE Price (p)", data["price_gbx"]),
        ("DCF Implied Price - Gordon Growth (p)", "='DCF Model'!C25"),  # Cross-sheet green link
        ("Upside / (Downside) %", "=(B6-B5)/B5"),                        # Dynamic upside formula
    ]
    for idx, (label, val) in enumerate(meta_rows, start=3):
        ws_sum[f"A{idx}"] = label
        cell = ws_sum[f"B{idx}"]
        cell.value = val

        # Apply institutional font colour based on whether cell is input, formula, or link
        if isinstance(val, str) and val.startswith("='"):
            cell.font = GREEN_LINK
            cell.number_format = '0.0"p"'
        elif isinstance(val, str) and val.startswith("="):
            cell.font = BLACK_FORMULA
            cell.number_format = "0.0%"
        elif isinstance(val, float):
            cell.font = BLUE_INPUT
            cell.number_format = '0.0"p"'

    # =========================================================================
    # TAB 2: DCF MODEL (LIVE FORMULAS)
    # =========================================================================
    ws_dcf = wb.create_sheet("DCF Model")
    ws_dcf["A1"] = "Key Model Assumptions (Blue = Hardcoded Inputs)"
    ws_dcf["A1"].font = Font(bold=True)

    # Write assumptions into cells B2 through B9 so forecast formulas can lock onto them ($B$2..$B$9)
    inputs = [
        ("Revenue Growth Rate", assumptions["rev_growth"], "0.0%"),          # B2
        ("Target EBIT Margin", assumptions["ebit_margin"], "0.0%"),          # B3
        ("UK Corporation Tax Rate", assumptions["tax_rate"], "0.0%"),        # B4
        ("D&A % of Revenue", assumptions["da_pct"], "0.0%"),                 # B5
        ("CapEx % of Revenue", assumptions["capex_pct"], "0.0%"),            # B6
        ("Change in NWC % of Revenue", assumptions["nwc_pct"], "0.0%"),      # B7
        ("WACC (Discount Rate)", dcf_res["wacc"], "0.00%"),                  # B8
        ("Terminal Growth Rate (g)", assumptions["terminal_growth"], "0.00%"),  # B9
    ]
    for r, (lbl, val, fmt) in enumerate(inputs, start=2):
        ws_dcf[f"A{r}"] = lbl
        c = ws_dcf[f"B{r}"]
        c.value = val
        c.font = BLUE_INPUT
        c.number_format = fmt

    # Forecast Table Header (Row 12): Column B = Base Year, Columns C..G = Years 1..5
    headers = ["Line Item (£m)", "Base Year", "Year 1", "Year 2", "Year 3", "Year 4", "Year 5"]
    for col_idx, h in enumerate(headers, start=1):
        cell = ws_dcf.cell(row=12, column=col_idx, value=h)
        cell.font = BOLD_HEADER
        cell.fill = HEADER_FILL

    # Base Year Revenue in B13 (converted to £ millions)
    ws_dcf["A13"] = "Revenue"
    ws_dcf["B13"] = float(data["historical"]["Revenue"].iloc[-1]) / 1e6
    ws_dcf["B13"].font = BLUE_INPUT
    ws_dcf["B13"].number_format = "£#,##0.0"

    row_labels = {
        14: "EBIT",
        15: "NOPAT",
        16: "(+) D&A",
        17: "(-) CapEx",
        18: "(-) Change in NWC",
        19: "Unlevered FCF",
    }
    for r, lbl in row_labels.items():
        ws_dcf[f"A{r}"] = lbl

    # Populate Years 1-5 (Columns C..G) with live Excel formulas referencing prior columns & $B$2..$B$7
    cols = ["C", "D", "E", "F", "G"]
    prev_cols = ["B", "C", "D", "E", "F"]
    for col, prev in zip(cols, prev_cols):
        ws_dcf[f"{col}13"] = f"={prev}13*(1+$B$2)"                 # Revenue_t = Revenue_{t-1} * (1 + g)
        ws_dcf[f"{col}14"] = f"={col}13*$B$3"                      # EBIT = Revenue * Margin
        ws_dcf[f"{col}15"] = f"={col}14*(1-$B$4)"                  # NOPAT = EBIT * (1 - Tax)
        ws_dcf[f"{col}16"] = f"={col}13*$B$5"                      # D&A
        ws_dcf[f"{col}17"] = f"={col}13*$B$6"                      # CapEx
        ws_dcf[f"{col}18"] = f"={col}13*$B$7"                      # Change in NWC
        ws_dcf[f"{col}19"] = f"={col}15+{col}16-{col}17-{col}18"   # UFCF = NOPAT + D&A - CapEx - dNWC

        for r in range(13, 20):
            ws_dcf[f"{col}{r}"].font = BLACK_FORMULA
            ws_dcf[f"{col}{r}"].number_format = "£#,##0.0"

    # Valuation Bridge (Rows 21..25): Note how Excel's =NPV(rate, C19:G19) discounts Year 1..5 cleanly
    debt_m = data["debt_gbp"] / 1e6
    minority_m = data["minority_interest_gbp"] / 1e6
    cash_m = data["cash_gbp"] / 1e6

    bridge_rows = [
        ("PV of 5-Yr UFCF (£m)", "=NPV(B8, C19:G19)", BLACK_FORMULA, "£#,##0.0"),
        ("PV of Terminal Value (£m)", "=((G19*(1+B9))/(B8-B9))/((1+B8)^5)", BLACK_FORMULA, "£#,##0.0"),
        ("Implied Enterprise Value (£m)", "=C21+C22", BLACK_FORMULA, "£#,##0.0"),
        ("Implied Equity Value (£m)", f"=C23-{debt_m}-{minority_m}+{cash_m}", BLACK_FORMULA, "£#,##0.0"),
        ("Implied Share Price (p)", f"=(C24*1000000/{data['diluted_shares']})*100", BLACK_FORMULA, '0.0"p"'),
    ]
    for idx, (lbl, formula, fnt, num_fmt) in enumerate(bridge_rows, start=21):
        ws_dcf[f"B{idx}"] = lbl
        cell = ws_dcf[f"C{idx}"]
        cell.value = formula
        cell.font = fnt
        cell.number_format = num_fmt

    # =========================================================================
    # TAB 3: TRADING COMPS
    # =========================================================================
    ws_comps = wb.create_sheet("Trading Comps")
    peers_df = comps_res["peers_table"]
    if not peers_df.empty:
        ws_comps.append(list(peers_df.columns))
        for row in peers_df.itertuples(index=False):
            ws_comps.append(list(row))

        # Inject dynamic =MEDIAN(...) formulas below the peer table
        last_r = len(peers_df) + 1
        ws_comps[f"B{last_r + 1}"] = "Peer Median"
        ws_comps[f"F{last_r + 1}"] = f"=MEDIAN(F2:F{last_r})"
        ws_comps[f"G{last_r + 1}"] = f"=MEDIAN(G2:G{last_r})"
        ws_comps[f"H{last_r + 1}"] = f"=MEDIAN(H2:H{last_r})"

    # =========================================================================
    # TAB 4: HISTORICAL FINANCIALS
    # =========================================================================
    ws_hist = wb.create_sheet("Historical Financials")
    hist_reset = data["historical"].reset_index().rename(columns={"index": "Fiscal Year"})
    ws_hist.append(list(hist_reset.columns))
    for row in hist_reset.itertuples(index=False):
        ws_hist.append(list(row))

    # Auto-fit column widths across all four worksheets so no '###' truncation occurs
    for sheet in wb.worksheets:
        for col in sheet.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            sheet.column_dimensions[col[0].column_letter].width = min(max_len + 4, 38)

    # Save workbook to an in-memory bytes buffer (no temporary disk files needed)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()