"""End-to-end offline journey: upload -> ask -> quiz -> flashcards -> progress -> delete."""
from __future__ import annotations

import pytest

from database import repository as repo
from services.progress_service import ProgressService
from utils import constants
from utils.error_handler import InsufficientEvidenceError


def test_full_learning_journey_without_network(
    workspace, app_settings, vector_store, fake_embeddings, ingest,
    retriever, rag_service, quiz_service, flashcard_service, fake_llm,
    sample_pdf_bytes, second_pdf_bytes,
):
    ws = workspace["workspace_id"]

    # 1. Upload and index two documents.
    ml = ingest(ws, sample_pdf_bytes, "ML_DBMS_Notes.pdf", app_settings, vector_store, fake_embeddings)
    net = ingest(ws, second_pdf_bytes, "Networks.pdf", app_settings, vector_store, fake_embeddings)
    assert ml.status == net.status == constants.DOC_STATUS_INDEXED
    assert len(repo.list_documents(ws)) == 2

    # 2. Supported question gets a grounded, cited answer.
    passages = retriever.retrieve("What is supervised learning?", ws)
    assert passages
    fake_llm.responses.append(
        {
            "status": "supported",
            "answer": "Supervised learning trains models on labelled data.",
            "sources": [{"chunk_id": passages[0].chunk_id}],
        }
    )
    answer = rag_service.answer_question("What is supervised learning?", ws)
    assert answer.supported
    assert answer.sources[0].file_name == "ML_DBMS_Notes.pdf"

    # 3. Unsupported question abstains honestly (no LLM call).
    before = len(fake_llm.calls)
    unsupported = rag_service.answer_question("What is the weather on Mars?", ws)
    assert unsupported.status == constants.STATUS_INSUFFICIENT_CONTEXT
    assert unsupported.answer == constants.FALLBACK_RESPONSE
    assert len(fake_llm.calls) == before

    # 4. Quiz: generate -> attempt -> grade -> persisted.
    chunk_id = passages[0].chunk_id
    fake_llm.responses.append(
        {
            "quiz_title": "Journey Quiz",
            "questions": [
                {
                    "id": "q1", "topic": "supervised learning", "type": "mcq",
                    "text": "What data does supervised learning use?",
                    "options": ["Labelled data", "Unlabelled data", "Music", "Video"],
                    "correct_option": 0,
                    "explanation": "Labels guide the model.",
                    "max_marks": 1, "source_ids": [chunk_id],
                },
                {
                    "id": "q2", "topic": "transactions", "type": "short_answer",
                    "text": "What is a database transaction?",
                    "expected_answer": "A logical unit of work.",
                    "rubric": {
                        "expected_answer": "A logical unit of work.",
                        "keywords": [
                            {"keywords": ["logical unit", "unit of work"], "marks": 1},
                            {"keywords": ["acid", "atomic"], "marks": 1},
                        ],
                    },
                    "explanation": "Transactions group statements.",
                    "max_marks": 2, "source_ids": [chunk_id],
                },
            ],
        }
    )
    quiz = quiz_service.generate_quiz(ws, "supervised learning", 5, "mixed", "medium")
    assert len(quiz.questions) == 2

    answers = {
        quiz.questions[0]["question_id"]: "0",
        quiz.questions[1]["question_id"]: "It is a logical unit of work with ACID.",
    }
    result = quiz_service.evaluate_quiz(ws, quiz.quiz_id, answers)
    assert result.percent == 100.0

    # 5. Flashcards generated and listed.
    fake_llm.responses.append(
        {
            "flashcards": [
                {
                    "id": "f1", "topic": "supervised learning",
                    "front": "What is labelled data?",
                    "back": "Data paired with the correct answers.",
                    "source_ids": [chunk_id],
                }
            ]
        }
    )
    cards = flashcard_service.generate_cards(ws, "supervised learning", 3)
    assert len(cards.cards) == 1
    assert flashcard_service.list_cards(ws)[0]["front_text"] == "What is labelled data?"

    # 6. Progress reflects the attempt.
    report = ProgressService().calculate_progress(ws)
    assert report.attempts == 1
    assert report.questions_answered == 2
    assert report.overall_accuracy == 100.0
    topic_names = {t.topic_name for t in report.topics}
    assert "supervised learning" in topic_names and "transactions" in topic_names

    # 7. Unsupported learning request abstains.
    with pytest.raises(InsufficientEvidenceError):
        flashcard_service.generate_cards(ws, "Underwater basket weaving", 3)

    # 8. Delete the ML document: its retrieval disappears, other data remains.
    repo.delete_document(ml.document_id, ws)
    vector_store.delete_document(ml.document_id, ws)
    assert retriever.retrieve("What is supervised learning?", ws) == []
    # Networking document still searchable.
    assert retriever.retrieve("TCP IP reliable packet routing", ws)

    # Progress history is untouched by document deletion (historical references).
    report_after = ProgressService().calculate_progress(ws)
    assert report_after.attempts == 1
    assert len(flashcard_service.list_cards(ws)) == 1
