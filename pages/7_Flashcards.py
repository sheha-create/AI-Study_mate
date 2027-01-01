"""Flashcards - generate, reveal and manage cards (FR-04)."""
import html

import streamlit as st

from services.flashcard_service import get_flashcard_service
from utils import constants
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

page_header(
    "Flashcards",
    "Question-and-answer cards from your documents - reveal the answer to self-test.",
    eyebrow="Practice · Module 06",
)

workspace_id = get_workspace_id()
documents = get_indexed_documents(workspace_id)

if not documents:
    empty_state(
        "No cards to revise yet",
        "Upload and process a PDF on My Documents first, then return here to generate a deck.",
        icon="upload",
    )
    st.page_link("pages/2_My_Documents.py", label="Go to My Documents")
    st.stop()

service = get_flashcard_service()
scope = document_scope_selector(workspace_id)

# --------------------------------------------------------------------------
# Generator
# --------------------------------------------------------------------------
topic = topic_selector(workspace_id, "Flashcard topic")
with st.form("card_config"):
    count = st.slider("Number of cards", 1, 20, 8)
    generate = st.form_submit_button("Generate flashcards", type="primary", use_container_width=True)

if generate:
    try:
        with st.spinner("Writing flashcards from your documents…"):
            generated = service.generate_cards(workspace_id, topic, count, scope)
        st.success(f"Added {len(generated.cards)} card(s) to your deck.")
    except InsufficientEvidenceError as exc:
        st.info(exc.user_message)
    except (LLMError, StudyMateError) as exc:
        st.error(friendly_error(exc))

# --------------------------------------------------------------------------
# Deck
# --------------------------------------------------------------------------
st.divider()
cards = service.list_cards(workspace_id)
st.subheader(f"Your deck ({len(cards)})")

if not cards:
    st.caption("No cards yet - generate some above to start revising.")
    st.stop()

topic_names = sorted({(c.get("topic_name") or "General") for c in cards})
filter_col, reveal_col, hide_col = st.columns([4, 1, 1])
filter_topic = filter_col.selectbox("Filter by topic", ["All topics"] + topic_names)
visible = [
    c for c in cards
    if filter_topic == "All topics" or (c.get("topic_name") or "General") == filter_topic
]
if reveal_col.button("Reveal all", key="reveal_all_cards", use_container_width=True):
    for c in visible:
        st.session_state[f"reveal_{c['flashcard_id']}"] = True
    st.rerun()
if hide_col.button("Hide all", key="hide_all_cards", use_container_width=True):
    for c in visible:
        st.session_state[f"reveal_{c['flashcard_id']}"] = False
    st.rerun()

for card in visible:
    card_id = card["flashcard_id"]
    reveal_key = f"reveal_{card_id}"
    if reveal_key not in st.session_state:
        st.session_state[reveal_key] = False

    with st.container(border=True):
        top_left, top_right = st.columns([5, 1])
        with top_left:
            st.markdown(
                f'<div class="sm-card-front">{html.escape(card["front_text"])}</div>',
                unsafe_allow_html=True,
            )
            st.caption(f"Topic: {card.get('topic_name') or 'General'}")
        with top_right:
            label = "Hide" if st.session_state[reveal_key] else "Reveal"
            if st.button(label, key=f"btn_{card_id}", use_container_width=True):
                st.session_state[reveal_key] = not st.session_state[reveal_key]
                st.rerun()

        if st.session_state[reveal_key]:
            st.markdown(
                f'<div class="sm-card-back">{html.escape(card["back_text"])}</div>',
                unsafe_allow_html=True,
            )
            if card.get("sources"):
                citations = resolve_citations(
                    card["sources"], workspace_id, card.get("topic_name") or topic, scope
                )
                if citations:
                    render_citations(citations, documents)
            if st.button("Delete card", key=f"del_{card_id}"):
                try:
                    service.delete_card(workspace_id, card_id)
                    st.session_state.pop(reveal_key, None)
                    st.rerun()
                except StudyMateError as exc:
                    st.error(exc.user_message)

st.caption(
    "Tip: try to answer out loud before revealing. Cards are saved to your workspace "
    "and survive restarts."
)
