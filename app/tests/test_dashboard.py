"""Render every dashboard page headlessly (Streamlit's AppTest) and check
that none of them raises an error, with and without data."""
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from flights import loader, pipeline

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")
PAGES = ["Overview", "Airlines", "Airports", "Delay patterns", "Will my flight be late?", "Data & pipeline"]


def render(page: str) -> AppTest:
    # Each test uses its own temporary storage: forget what previous tests cached
    st.cache_data.clear()
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value(page).run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_pages_without_data(storage, page):
    at = render(page)
    assert not at.exception, at.exception


@pytest.mark.parametrize("page", PAGES)
def test_pages_with_data(storage, page):
    loader.load_months(storage, ["flights_2015_01.csv.gz", "flights_2015_02.csv.gz"])
    assert pipeline.run(storage) == 0
    at = render(page)
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
    assert not at.info, "page still says 'no data' although data was loaded"


def test_load_button_copies_to_landing(storage):
    at = render("Data & pipeline")
    at.multiselect[0].set_value(["flights_2015_02.csv.gz"]).run()
    at.button[0].click().run()
    assert not at.exception
    assert storage.list("landing") == ["flights_2015_02.csv.gz"]


def test_data_page_is_password_protected(storage, monkeypatch):
    from flights import config

    monkeypatch.setattr(config, "ADMIN_PASSWORD", "s3cret")
    at = render("Data & pipeline")
    assert len(at.multiselect) == 0  # hidden until the password is typed
    at.text_input[0].input("s3cret").run()
    assert len(at.multiselect) == 1
