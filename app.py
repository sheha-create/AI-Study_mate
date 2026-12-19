"""AI StudyMate entry point.

Runs the navigation declared in utils.ui_helpers; page content lives in
pages/ (per the PRD folder structure).
"""
import sys
from pathlib import Path

# Make project modules importable regardless of how/where the app is launched.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

st.set_page_config(
    page_title="AI StudyMate · Document Q&A + Learning Companion",
    page_icon="📚",
    layout="wide",
)

from utils.ui_helpers import run_navigation  # noqa: E402

run_navigation()
