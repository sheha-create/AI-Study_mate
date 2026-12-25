"""Understand Concepts - simple grounded explanations (FR-03)."""
import streamlit as st

from services.explanation_service import get_explanation_service
from utils.error_handler import InsufficientEvidenceError, LLMError, StudyMateError, friendly_error
from utils.ui_helpers import (
    document_scope_selector,
    empty_state,
    get_indexed_documents,
    get_workspace_id,
    page_header,
    render_citations,
    resolve_citations,
    topic_selector,
)
from utils import constants

page_header(
    "Understand Concepts",
    "Simple explanations, definitions and examples drawn from your own material.",
    eyebrow="Study · Module 03",
)

workspace_id = get_workspace_id()
documents = get_indexed_documents(workspace_id)

if not documents:
    empty_state(
        "Nothing indexed to explain yet",
        "Upload and process a PDF on My Documents first - explanations are "
        "grounded in indexed material only.",
        icon="upload",
    )
    st.page_link("pages/2_My_Documents.py", label="Go to My Documents")
    st.stop()

scope = document_scope_selector(workspace_id)
topic = topic_selector(workspace_id, "Which topic should we explain?")

if "explanation_result" not in st.session_state:
    st.session_state.explanation_result = None

if st.button("Explain this topic", type="primary", disabled=not topic.strip()):
    try:
        with st.spinner("Preparing a simple explanation…"):
            payload = get_explanation_service().explain(topic.strip(), workspace_id, scope)
        st.session_state.explanation_result = {"topic": topic.strip(), "payload": payload}
    except InsufficientEvidenceError as exc:
        st.session_state.explanation_result = None
        st.info(exc.user_message)
    except (LLMError, StudyMateError) as exc:
        st.session_state.explanation_result = None
        st.error(friendly_error(exc))

result = st.session_state.explanation_result
if result and result["topic"] == topic.strip():
    payload = result["payload"]
    st.divider()

    st.markdown("### In simple terms")
    st.write(payload.simple_explanation)

    if payload.definitions:
        st.markdown("### Definitions")
        for definition in payload.definitions:
            st.markdown(f"- **{definition.term}** — {definition.meaning}")

    if payload.examples:
        st.markdown("### Examples")
        for example in payload.examples:
            with st.container(border=True):
                if example.illustrative:
                    st.markdown(
                        "**Illustrative example** — constructed by the AI, "
                        "not quoted from your document"
                    )
                else:
                    st.markdown("📖 **Example from your document**")
                st.markdown(f"**{example.title}**")
                st.write(example.description)

    citations = resolve_citations(payload.source_ids, workspace_id, result["topic"], scope)
    if citations:
        render_citations(citations, documents)
    st.caption(
        "Grounded in your documents. Illustrative examples are clearly labelled "
        "and are not claimed to come from the source."
    )
else:
    st.caption("Pick a topic from your documents and press Explain.")
