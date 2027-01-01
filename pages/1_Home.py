"""Home - landing introduction, live status and module shortcuts."""
import streamlit as st

from config import get_settings
from database import repository as repo
from utils import constants
from utils.ui_helpers import get_workspace_id, icon_svg, render_topbar

render_topbar()

settings = get_settings()
workspace_id = get_workspace_id()

# --------------------------------------------------------------------------
# Landing hero - headline, lead, sample questions (they open Ask AI prefilled)
# --------------------------------------------------------------------------
headline_words = "Study from what you actually wrote.".split()
headline_html = "".join(
    f'<span class="w" style="--i:{i}">{word}</span> ' for i, word in enumerate(headline_words)
)

st.markdown(
    f"""
<section class="sm-land-hero">
  <span class="sm-tag">Document-grounded study assistant</span>
  <h1 class="sm-big">{headline_html}</h1>
  <p class="sm-lead">Upload your notes and ask anything. Every answer shows the page
  it came from, or says plainly that your material doesn't cover it.</p>
</section>
""",
    unsafe_allow_html=True,
)

landing_questions = [
    "What are the main topics in my notes?",
    "Explain the most important concept simply",
    "Who won the 2022 World Cup?",
]
question_columns = st.columns(3, gap="medium")
for index, (column, question) in enumerate(zip(question_columns, landing_questions)):
    with column:
        if st.button(question, key=f"home_ask_{index}", use_container_width=True):
            st.session_state["prefill_question"] = question
            st.switch_page("pages/3_Ask_AI.py")

# --------------------------------------------------------------------------
# Marquee divider
# --------------------------------------------------------------------------
mq_items = ["Page citations", "Quizzes", "Flashcards", "Weak-topic tracking", "Plain explanations"]
mq_half = "".join(f"<span>{item}</span>" for item in mq_items) * 3
st.markdown(
    f'<div class="sm-mq" aria-hidden="true"><div>{mq_half * 2}</div></div>',
    unsafe_allow_html=True,
)

# --------------------------------------------------------------------------
# Workspace band + live stats
# --------------------------------------------------------------------------
st.markdown(
    """
<div class="sm-band">
  <h2>Your notes, with proof.</h2>
  <p>Every answer points to a page. Pick a question above and check the source
  behind it yourself.</p>
</div>
""",
    unsafe_allow_html=True,
)

documents = repo.list_documents(workspace_id)
indexed = [d for d in documents if d["status"] == constants.DOC_STATUS_INDEXED]
attempts = repo.list_attempts(workspace_id)
cards = repo.list_flashcards(workspace_id)
topics = repo.list_topics(workspace_id)

stat_columns = st.columns(4, gap="medium")
stats = [
    ("Documents", len(indexed)),
    ("Quiz attempts", len(attempts)),
    ("Flashcards", len(cards)),
    ("Topics explored", len(topics)),
]
for column, (label, value) in zip(stat_columns, stats):
    with column:
        with st.container(border=True):
            st.metric(label, value)

# --------------------------------------------------------------------------
# How it works + getting started
# --------------------------------------------------------------------------
st.write("")
left, right = st.columns(2, gap="large")

with left:
    st.markdown(
        '<div class="sm-section"><h2>How it works</h2>'
        '<p class="sm-sub">Six steps, all inside this app.</p></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
<ol class="sm-steps">
  <li>Upload one or more text-based PDFs</li>
  <li>Text is extracted per page, chunked and embedded</li>
  <li>Ask questions, or request an explanation or summary</li>
  <li>Practise with quizzes and flashcards from the same pages</li>
  <li>Answers are graded and results are stored</li>
  <li>Revisit weak topics until the scores climb</li>
</ol>
""",
        unsafe_allow_html=True,
    )

with right:
    st.markdown(
        '<div class="sm-section"><h2>Getting started</h2>'
        '<p class="sm-sub">Your progress through the first four moves.</p></div>',
        unsafe_allow_html=True,
    )
    checks = [
        ("Index your first PDF", len(indexed) > 0),
        (
            "Ask your first question",
            bool(st.session_state.get("has_asked_question") or st.session_state.get("chat_history")),
        ),
        ("Take your first quiz", len(attempts) > 0),
        ("Review your progress", len(attempts) > 0),
    ]
    check_items = "".join(
        f'<li class="{"is-done" if done else ""}">'
        f'<span class="sm-box">{icon_svg("check") if done else ""}</span>'
        f"{label}</li>"
        for label, done in checks
    )
    st.markdown(f'<ul class="sm-checks">{check_items}</ul>', unsafe_allow_html=True)
    st.page_link(
        "pages/2_My_Documents.py",
        label="Start with an upload",
        use_container_width=True,
    )

# --------------------------------------------------------------------------
# Feature modules
# --------------------------------------------------------------------------
st.markdown(
    '<div class="sm-section"><h2>Everything in one workspace</h2>'
    '<p class="sm-sub">Eight modules over the material you upload — nothing to '
    'configure, no other tools to open.</p></div>',
    unsafe_allow_html=True,
)

features = [
    ("file", "My Documents", "Upload PDFs, extract pages, chunk and index them for search.", "pages/2_My_Documents.py"),
    ("chat", "Ask AI", "Natural-language answers with filename + page citations.", "pages/3_Ask_AI.py"),
    ("bulb", "Understand Concepts", "Simple explanations, definitions and examples.", "pages/4_Understand_Concepts.py"),
    ("book", "Summaries & Revision", "Topic overviews, key concepts and quick revision points.", "pages/5_Summaries_Revision.py"),
    ("flask", "Quiz Zone", "MCQs and short answers, graded with feedback.", "pages/6_Quiz_Zone.py"),
    ("cards", "Flashcards", "Question-and-answer cards with reveal for active recall.", "pages/7_Flashcards.py"),
    ("chart", "My Progress", "Scores, weak topics and practice recommendations.", "pages/8_My_Progress.py"),
]

for row_start in range(0, len(features), 3):
    cols = st.columns(3, gap="medium")
    for col, (icon, title, description, path) in zip(cols, features[row_start : row_start + 3]):
        with col:
            with st.container(border=True):
                st.markdown(
                    f'<div class="sm-card-head">{icon_svg(icon)}<h4>{title}</h4></div>',
                    unsafe_allow_html=True,
                )
                st.caption(description)
                st.page_link(path, label=f"Open {title}", use_container_width=True)

# --------------------------------------------------------------------------
# Configuration notice
# --------------------------------------------------------------------------
if not settings.has_llm_key:
    st.warning(
        "AI generation is disabled until an API key is configured. "
        "Uploads, search, progress and history all work without it.",
        icon="🔑",
    )
    with st.expander("How to enable AI generation (Gemini Flash)"):
        st.markdown(
            """
1. Create an API key at [Google AI Studio](https://aistudio.google.com/apikey).
2. Create a `.env` file in the project root (copy `.env.example`).
3. Add `GEMINI_API_KEY=your_key_here` and restart the app.

Everything else (upload, retrieval, abstention, progress) runs fully offline.
"""
        )

# --------------------------------------------------------------------------
# CTA + footer
# --------------------------------------------------------------------------
st.markdown(
    '<section class="sm-cta"><h2 class="sm-big">Ready for proof?</h2></section>',
    unsafe_allow_html=True,
)

cta_left, cta_center, cta_right = st.columns([2, 3, 2])
with cta_center:
    if st.button(
        "Open workspace", key="cta_open_workspace", use_container_width=True, type="primary"
    ):
        st.switch_page("pages/2_My_Documents.py")

st.markdown(
    f'<div class="sm-foot"><span>{constants.APP_NAME} — learn from your own material.</span>'
    f"<span>Specification: PRD/TRD v{constants.APP_VERSION} · docs/</span></div>",
    unsafe_allow_html=True,
)
