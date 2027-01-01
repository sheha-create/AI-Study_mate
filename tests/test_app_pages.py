"""Application smoke tests: every page boots without exceptions (Streamlit AppTest)."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent

PAGES = [
    "pages/1_Home.py",
    "pages/2_My_Documents.py",
    "pages/3_Ask_AI.py",
    "pages/4_Understand_Concepts.py",
    "pages/5_Summaries_Revision.py",
    "pages/6_Quiz_Zone.py",
    "pages/7_Flashcards.py",
    "pages/8_My_Progress.py",
]


@pytest.fixture(scope="module")
def app_test():
    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=60)
    at.run()
    return at


def test_home_page_loads(app_test):
    assert len(app_test.exception) == 0, app_test.exception[0].message if app_test.exception else ""


@pytest.mark.parametrize("page", PAGES)
def test_page_loads_without_exception(app_test, page):
    app_test.switch_page(page)
    app_test.run()
    assert len(app_test.exception) == 0, (
        app_test.exception[0].message if app_test.exception else ""
    )


def test_home_shows_branding_and_modules(app_test):
    app_test.switch_page("pages/1_Home.py")
    app_test.run()
    assert len(app_test.exception) == 0
    markdown_text = " ".join(m.value for m in app_test.markdown)
    assert "AI StudyMate" in markdown_text
    # Live status metrics and shortcuts to core modules exist.
    assert len(app_test.metric) == 4
    assert len(app_test.get("page_link")) >= 3
