import pytest

from load import parse_lease_months, parse_month, parse_storey


def test_parse_month_ok() -> None:
    assert parse_month("2024-05") == "2024-05"


@pytest.mark.parametrize("bad", ["2024-5", "24-05", "2024/05", "", "May 2024"])
def test_parse_month_rejects_bad_text(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_month(bad)


def test_parse_storey() -> None:
    assert parse_storey("04 TO 06") == (4, 6)


def test_parse_lease_years_and_months() -> None:
    assert parse_lease_months("61 years 04 months") == 736


def test_parse_lease_years_only() -> None:
    assert parse_lease_months("61 years") == 732