# Fetches: CompanyNumber, IncorporationDate, FilingStatus, and SICCode

import os
import requests
from dotenv import load_dotenv

# Load variables from local .env file
load_dotenv()

# Base URLs for Companies House API
BASE_URL = "https://api.company-information.service.gov.uk"
SEARCH_URL = f"{BASE_URL}/search/companies"

def _resolve_api_key(explicit_key: str | None = None) -> str | None:
    if explicit_key:
        return explicit_key
    if os.getenv("CH_API_KEY"):
        return os.getenv("CH_API_KEY")

    try:
        import streamlit as st
        return st.secrets.get("CH_API_KEY")
    except Exception:
        return None

def get_company_profile(company_name: str, api_key: str | None = None) -> dict:
    """
    Searches Companies House by registered name and retrieves the profile.

    Arguments:
        company_name: legal/trading name
        api_key: Optional API key override

    Returns:
        Dictionary
    """
    key = _resolve_api_key(api_key)
    if not key:
        return {"error": "Missing CH_API_KEY"}

    try:
        search_resp = requests.get(
            SEARCH_URL,
            params={"q": company_name, "items_per_page": 1},
            auth=(key, ""),
            timeout=10,
        )
        search_resp.raise_for_status()

        items = search_resp.json().get("items", [])
        if not items:
            return {
                "error": f"No Companies House record found for '{company_name}'"
            }

        company_number = items[0].get("company_number")
        if not company_number:
            return {
                "error": f"No company number returned for '{company_name}'"
            }

        profile_resp = requests.get(
            f"{BASE_URL}/company/{company_number}",
            auth=(key, ""),
            timeout=10,
        )
        profile_resp.raise_for_status()
        data = profile_resp.json()
    except requests.Timeout:
        return {"error": "Companies House request timed out"}
    except requests.RequestException as exc:
        return {"error": f"Companies House API request failed: {exc}"}
    except ValueError:
        return {"error": "Companies House returned invalid JSON"}

    return {
        "company_name": data.get("company_name"),
        "company_number": data.get("company_number"),
        "status": data.get("company_status"),
        "incorporated_on": data.get("date_of_creation"),
        "sic_codes": data.get("sic_codes", []),
        "next_accounts_due": data.get("accounts", {}).get("next_due"),
    }