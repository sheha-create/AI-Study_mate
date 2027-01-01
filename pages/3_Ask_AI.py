"""Ask AI - grounded Q&A with page-level citations (FR-02, FR-06)."""
from types import SimpleNamespace

import streamlit as st

from config import get_settings
from database import repository as repo
from services.rag_service import get_rag_service
from utils import constants
from utils.error_handler import InsufficientEvidenceError, LLMError, StudyMateError, friendly_error
from utils.ui_helpers import (
    document_scope_selector,
    empty_state,
    get_indexed_documents,
    get_workspace_id,
    page_header,
)

page_header(
    "Ask AI",
    "Every factual claim is grounded in retrieved passages and cites a file + page.",
    eyebrow="Study · Module 02",
)

settings = get_settings()
workspace_id = get_workspace_id()
documents = get_indexed_documents(workspace_id)

if not documents:
    empty_state(
        "Nothing indexed to ask about yet",
        "Upload and process a PDF on My Documents first - this page answers "
        "questions from indexed material only.",
        icon="upload",
    )
    st.page_link("pages/2_My_Documents.py", label="Go to My Documents")
    st.stop()

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "prefill_question" in st.session_state:
    st.session_state["ask_question"] = st.session_state.pop("prefill_question")

# --------------------------------------------------------------------------
# Example questions (click to prefill)
# --------------------------------------------------------------------------
st.markdown('<span class="sm-eyebrow">Try one of these</span>', unsafe_allow_html=True)
sample_columns = st.columns(4)
samples = [
    "What are the main topics in my notes?",
    "Explain the most important concept simply",
    "How does this process work step by step?",
    "Give me key definitions to remember",
]
for column, sample in zip(sample_columns, samples):
    if column.button(sample, key=f"sample_{sample}", use_container_width=True):
        st.session_state["prefill_question"] = sample
        st.rerun()

scope = document_scope_selector(workspace_id)

# --------------------------------------------------------------------------
# Ask
# --------------------------------------------------------------------------
with st.form("ask_form"):
    question = st.text_area(
        "Your question",
        key="ask_question",
        height=110,
        placeholder="e.g. What is a database transaction and why is it atomic?",
    )
    submitted = st.form_submit_button("Ask", type="primary", use_container_width=True)

if submitted and question and question.strip():
    try:
        with st.spinner("Searching your documents and composing an answer…"):
            result = get_rag_service().answer_question(
                question.strip(), workspace_id, document_ids=scope
            )
        st.session_state["has_asked_question"] = True
        st.session_state.chat_history.append(
            {
                "question": question.strip(),
                "status": result.status,
                "answer": result.answer,
                "sources": [
                    {"chunk_id": s.chunk_id, "file_name": s.file_name, "page_number": s.page_number}
                    for s in result.sources
                ],
                "elapsed": result.elapsed_seconds,
            }
        )
    except (LLMError, InsufficientEvidenceError, StudyMateError) as exc:
        st.error(friendly_error(exc))

# --------------------------------------------------------------------------
# Conversation
# --------------------------------------------------------------------------
if st.session_state.chat_history:
    header_left, header_right = st.columns([4, 1])
    header_left.subheader("Conversation")
    if header_right.button("Clear", key="clear_chat"):
        st.session_state.chat_history = []
        st.rerun()

    for entry in reversed(st.session_state.chat_history):
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            if entry["status"] == constants.STATUS_SUPPORTED:
                st.write(entry["answer"])
                sources = [SimpleNamespace(**s) for s in entry["sources"]]
                from utils.ui_helpers import render_citations

                render_citations(sources, documents)
            else:
                st.info(entry["answer"])
            elapsed = entry["elapsed"]
            note = f"{elapsed:.1f}s"
            if elapsed > 10:
                note += " (above the 10 s target - retry for a faster answer)"
            st.caption(note)
else:
    st.caption("Ask anything about your uploaded material - unsupported questions are answered honestly.")
