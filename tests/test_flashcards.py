"""TC-18, TC-19: flashcard generation, validation, reveal data and deck management."""
from __future__ import annotations

import pytest

from database import repository as repo
from utils import constants
from utils.error_handler import InsufficientEvidenceError, LLMError


def _chunk_id(retriever, workspace, query="supervised learning labelled data"):
    passages = retriever.retrieve(query, workspace["workspace_id"])
    assert passages, "fixture documents must be retrievable"
    return passages[0].chunk_id


def _card(cid, front, back, chunk_id):
    return {
        "id": cid,
        "topic": "supervised learning",
        "front": front,
        "back": back,
        "source_ids": [chunk_id],
    }


def test_generate_cards_persists_deck(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {
            "flashcards": [
                _card("f1", "What is supervised learning?", "Learning from labelled data.", chunk_id),
                _card("f2", "Define a label.", "The correct output for an example.", chunk_id),
            ]
        }
    )
    generated = flashcard_service.generate_cards(
        workspace["workspace_id"], "supervised learning", 5
    )
    assert len(generated.cards) == 2

    deck = flashcard_service.list_cards(workspace["workspace_id"])
    assert len(deck) == 2
    assert all(c["front_text"] for c in deck)
    assert all(c["back_text"] for c in deck)
    assert all(c["sources"] == [chunk_id] for c in deck)
    assert all(c["topic_name"] == "supervised learning" for c in deck)


def test_generation_respects_count_limit(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {
            "flashcards": [
                _card("f1", "Q1?", "A1.", chunk_id),
                _card("f2", "Q2?", "A2.", chunk_id),
                _card("f3", "Q3?", "A3.", chunk_id),
            ]
        }
    )
    generated = flashcard_service.generate_cards(
        workspace["workspace_id"], "supervised learning", 2
    )
    assert len(generated.cards) == 2


def test_uncited_cards_are_dropped(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    good = _card("f1", "What is labelled data?", "Data with known answers.", chunk_id)
    bad = _card("f2", "Mystery card?", "No citation.", "ghost_chunk")
    fake_llm.responses.append({"flashcards": [good, bad]})
    generated = flashcard_service.generate_cards(
        workspace["workspace_id"], "supervised learning", 5
    )
    assert len(generated.cards) == 1
    assert generated.cards[0]["front_text"] == "What is labelled data?"


def test_fully_uncited_generation_abstains(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    bad = _card("f1", "Q?", "A.", "ghost_chunk")
    fake_llm.responses.extend(
        [{"flashcards": [bad]}, {"flashcards": [bad]}]
    )
    with pytest.raises(InsufficientEvidenceError) as excinfo:
        flashcard_service.generate_cards(workspace["workspace_id"], "supervised learning", 3)
    assert excinfo.value.user_message == constants.FALLBACK_RESPONSE


def test_unsupported_topic_abstains_without_llm_call(
    flashcard_service, fake_llm, indexed_docs, workspace
):
    with pytest.raises(InsufficientEvidenceError):
        flashcard_service.generate_cards(workspace["workspace_id"], "Ancient pottery", 3)
    assert fake_llm.calls == []


def test_duplicate_fronts_are_rejected_then_repaired(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    duplicated = {
        "flashcards": [
            _card("f1", "Same front?", "A.", chunk_id),
            _card("f2", "Same front?", "B.", chunk_id),
        ]
    }
    unique = {
        "flashcards": [
            _card("f1", "What is a label?", "The correct answer.", chunk_id),
            _card("f2", "What is a model?", "The trained function.", chunk_id),
        ]
    }
    fake_llm.responses.extend([duplicated, unique])
    generated = flashcard_service.generate_cards(
        workspace["workspace_id"], "supervised learning", 5
    )
    assert len(generated.cards) == 2
    assert len(fake_llm.calls) == 2  # one bounded repair


def test_repeated_duplicates_raise_bounded_error(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    duplicated = {
        "flashcards": [
            _card("f1", "Same front?", "A.", chunk_id),
            _card("f2", "Same front?", "B.", chunk_id),
        ]
    }
    fake_llm.responses.extend([duplicated, duplicated])
    with pytest.raises(LLMError):
        flashcard_service.generate_cards(workspace["workspace_id"], "supervised learning", 5)
    assert len(fake_llm.calls) == 2


def test_deck_survives_restart(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace, db, app_settings
):
    """TC-20: saved data must survive a process/database restart."""
    from database import db_connection as db_conn

    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {"flashcards": [_card("f1", "Persisted?", "Yes.", chunk_id)]}
    )
    flashcard_service.generate_cards(workspace["workspace_id"], "supervised learning", 3)

    # Simulate restart: drop the connection state, reopen the same file.
    db_conn.set_database_path(None)
    db_conn.set_database_path(app_settings.sqlite_db_path)

    deck = flashcard_service.list_cards(workspace["workspace_id"])
    assert len(deck) == 1
    assert deck[0]["front_text"] == "Persisted?"


def test_delete_card_roundtrip(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {"flashcards": [_card("f1", "Delete me?", "Sure.", chunk_id)]}
    )
    generated = flashcard_service.generate_cards(
        workspace["workspace_id"], "supervised learning", 3
    )
    card_id = generated.cards[0]["flashcard_id"]

    assert flashcard_service.delete_card(workspace["workspace_id"], card_id) is True
    assert flashcard_service.list_cards(workspace["workspace_id"]) == []
    # Foreign workspace cannot delete it.
    assert flashcard_service.delete_card("workspace999", card_id) is False


def test_uncited_flashcards_are_repaired_on_retry(
    flashcard_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    bad = _card("f1", "Uncited card?", "No valid source.", "ghost_chunk")
    good = _card("f1", "What is supervised learning?", "Learning from labelled data.", chunk_id)
    fake_llm.responses.extend([{"flashcards": [bad]}, {"flashcards": [good]}])
    generated = flashcard_service.generate_cards(
        workspace["workspace_id"], "supervised learning", 3
    )
    assert len(generated.cards) == 1
    assert generated.cards[0]["sources"] == [chunk_id]
    assert len(fake_llm.calls) == 2


def test_empty_flashcards_list_abstains_cleanly(
    flashcard_service, fake_llm, indexed_docs, workspace
):
    fake_llm.responses.append({"flashcards": []})
    with pytest.raises(InsufficientEvidenceError):
        flashcard_service.generate_cards(workspace["workspace_id"], "supervised learning", 3)
    assert len(fake_llm.calls) == 1
