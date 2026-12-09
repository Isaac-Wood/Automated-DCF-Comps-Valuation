# Automated-DCF-Comps-Valuation
## Repository Structure & Architecture

The codebase follows a modular separation-of-concerns architecture, isolating financial valuation logic from data ingestion, Excel report generation, and the interactive frontend:

```text
uk-dcf-comps-engine/
├── app.py                  # Interactive Streamlit web application & Plotly visualisations
├── data_loader.py          # LSE (.L) market data, IFRS statements & GBp/GBP normalisation
├── companies_house.py      # Companies House REST API client for UK entity metadata
├── dcf.py                  # Unlevered FCF projections, UK Gilt WACC & sensitivity engine
├── comps.py                # LSE peer trading multiples (EV/Revenue, EV/EBITDA, P/E)
├── excel_exporter.py       # Formula-driven, 4-tab institutional .xlsx model generator
├── requirements.txt        # Reproducible Python dependency manifest
└── tests/
    ├── test_data_loader.py # Pytest suite for IFRS balance sheet identities & GBp scaling
    └── test_dcf.py         # Pytest suite for UFCF, WACC, terminal value & edge cases