from flights import clean
from flights.sample import AIRPORTS, make_month


def test_parse_month_key():
    assert clean.parse_month_key("flights_2015_01.csv.gz") == "2015-01"
    assert clean.parse_month_key("flights.csv") is None
    assert clean.parse_month_key("flights_2015_1.csv.gz") is None


def test_clean_month_rules():
    raw = make_month(2015, 1, 3000)
    raw.loc[0:9, "AIRLINE"] = None  # 10 rows with a missing key field
    silver, report = clean.clean_month(raw, AIRPORTS)

    assert report["rows_in"] == 3000
    assert report["dropped_missing_fields"] == 10
    assert report["rows_out"] == len(silver) == 2990
    # Cause minutes are never empty after cleaning
    assert silver[clean.CAUSE_COLUMNS].isna().sum().sum() == 0
    # Cancelled flights have no delay label, arrived flights always have one
    assert silver.loc[silver["CANCELLED"] == 1, "IS_DELAYED"].isna().all()
    arrived = (silver["CANCELLED"] == 0) & (silver["DIVERTED"] == 0)
    assert silver.loc[arrived, "IS_DELAYED"].notna().all()
    assert silver["DEP_HOUR"].between(0, 23).all()


def test_october_numeric_airport_codes_are_dropped():
    raw = make_month(2015, 10, 2000)
    silver, report = clean.clean_month(raw, AIRPORTS)
    assert report["dropped_unknown_airport"] > 1000
    assert silver["ORIGIN_AIRPORT"].astype(str).str.fullmatch(r"[A-Z]{3}").all()
