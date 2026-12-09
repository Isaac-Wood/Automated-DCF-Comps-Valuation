from unittest.mock import Mock, patch

import companies_house


def test_get_company_profile():
    search_response = Mock()
    search_response.json.return_value = {
        "items": [{"company_number": "12345678"}]
    }
    search_response.raise_for_status.return_value = None

    profile_response = Mock()
    profile_response.json.return_value = {
        "company_name": "Example Ltd",
        "company_number": "12345678",
        "company_status": "active",
        "date_of_creation": "2020-01-01",
        "sic_codes": ["62020"],
        "accounts": {"next_due": "2026-12-31"},
    }
    profile_response.raise_for_status.return_value = None

    with patch.object(
        companies_house.requests,
        "get",
        side_effect=[search_response, profile_response],
    ) as get:
        result = companies_house.get_company_profile(
            "Example Ltd",
            api_key="test-key",
        )

    assert result == {
        "company_name": "Example Ltd",
        "company_number": "12345678",
        "status": "active",
        "incorporated_on": "2020-01-01",
        "sic_codes": ["62020"],
        "next_accounts_due": "2026-12-31",
    }
    assert get.call_args_list[0].args[0].endswith("/search/companies")
    assert get.call_args_list[1].args[0].endswith("/company/12345678")


def test_get_company_profile_missing_key():
    with patch.object(companies_house, "_resolve_api_key", return_value=None):
        result = companies_house.get_company_profile("Example Ltd")

    assert result == {"error": "Missing CH_API_KEY"}
