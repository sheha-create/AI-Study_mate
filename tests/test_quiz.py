"""TC-14 to TC-17: quiz generation, validation, grading and persistence."""
from __future__ import annotations

import pytest

from database import repository as repo
from services.quiz_service import grade_short_answer, normalize_rubric, normalize_text
from utils import constants
from utils.error_handler import InsufficientEvidenceError, LLMError, ValidationError


def _chunk_id(retriever, workspace, query="supervised learning labelled data"):
    passages = retriever.retrieve(query, workspace["workspace_id"])
    assert passages, "fixture documents must be retrievable"
    return passages[0].chunk_id


def _mcq_question(chunk_id, qid="q1"):
    return {
        "id": qid,
        "topic": "supervised learning",
        "type": "mcq",
        "text": "Which data does supervised learning use?",
        "options": ["Labelled data", "Unlabelled data", "Random data", "No data"],
        "correct_option": 0,
        "explanation": "Supervised learning trains on labelled examples.",
        "max_marks": 1,
        "source_ids": [chunk_id],
    }


def _short_question(chunk_id, qid="q2"):
    return {
        "id": qid,
        "topic": "transactions",
        "type": "short_answer",
        "text": "What does atomicity guarantee?",
        "expected_answer": "All statements succeed or roll back.",
        "rubric": {
            "expected_answer": "All statements succeed or roll back.",
            "keywords": [
                {"keywords": ["all statements", "everything"], "marks": 2},
                {"keywords": ["roll back", "rollback"], "marks": 3},
            ],
        },
        "explanation": "Atomicity is all-or-nothing.",
        "max_marks": 2,
        "source_ids": [chunk_id],
    }


# --------------------------------------------------------------------------
# Generation (TC-14)
# --------------------------------------------------------------------------
def test_generate_quiz_persists_valid_questions(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {
            "quiz_title": "ML & DBMS Quiz",
            "questions": [_mcq_question(chunk_id), _short_question(chunk_id)],
        }
    )
    quiz = quiz_service.generate_quiz(
        workspace["workspace_id"], "supervised learning", 5, "mixed", "medium"
    )

    assert quiz.quiz_id.startswith("quiz")
    assert quiz.title == "ML & DBMS Quiz"
    assert len(quiz.questions) == 2

    rows = repo.get_quiz_questions(quiz.quiz_id, workspace["workspace_id"])
    mcq, short = rows[0], rows[1]
    assert mcq["question_type"] == "mcq"
    assert mcq["options"] == ["Labelled data", "Unlabelled data", "Random data", "No data"]
    assert mcq["correct_answer"] == "0"
    assert mcq["max_marks"] == 1
    assert mcq["sources"] == [chunk_id]
    assert mcq["topic_name"] == "supervised learning"

    assert short["question_type"] == "short_answer"
    assert short["rubric"]["expected_answer"] == "All statements succeed or roll back."
    # Rubric keyword marks are normalised to sum to max_marks (2).
    assert abs(sum(r["marks"] for r in short["rubric"]["keywords"]) - 2.0) < 0.05


def test_generation_respects_requested_count(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {
            "quiz_title": "Big quiz",
            "questions": [
                _mcq_question(chunk_id, "q1"),
                _mcq_question(chunk_id, "q2"),
                _mcq_question(chunk_id, "q3"),
            ],
        }
    )
    quiz = quiz_service.generate_quiz(
        workspace["workspace_id"], "supervised learning", 2, "mcq", "easy"
    )
    assert len(quiz.questions) == 2


def test_uncited_questions_are_dropped_then_repaired(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    bad = _mcq_question(chunk_id, "q1")
    bad["source_ids"] = ["not_a_real_chunk"]
    good = _mcq_question(chunk_id, "q1")
    fake_llm.responses.extend(
        [
            {"quiz_title": "Quiz", "questions": [bad]},
            {"quiz_title": "Quiz", "questions": [good]},
        ]
    )
    quiz = quiz_service.generate_quiz(
        workspace["workspace_id"], "supervised learning", 3, "mcq", "medium"
    )
    assert len(quiz.questions) == 1
    assert quiz.questions[0]["sources"] == [chunk_id]
    assert len(fake_llm.calls) == 2
    assert "source_ids" in fake_llm.calls[1]["user"]


def test_fully_uncited_generation_abstains(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    bad = _mcq_question("whatever", "q1")
    bad["source_ids"] = ["ghost"]
    fake_llm.responses.extend(
        [
            {"quiz_title": "Quiz", "questions": [bad]},
            {"quiz_title": "Quiz", "questions": [bad]},
        ]
    )
    with pytest.raises(InsufficientEvidenceError) as excinfo:
        quiz_service.generate_quiz(
            workspace["workspace_id"], "supervised learning", 3, "mcq", "medium"
        )
    assert excinfo.value.user_message == constants.FALLBACK_RESPONSE


def test_empty_question_list_abstains(quiz_service, fake_llm, indexed_docs, workspace):
    fake_llm.responses.append({"quiz_title": "Nothing", "questions": []})
    with pytest.raises(InsufficientEvidenceError):
        quiz_service.generate_quiz(
            workspace["workspace_id"], "supervised learning", 3, "mcq", "medium"
        )


def test_invalid_mcq_is_rejected_and_repaired(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    invalid = _mcq_question(chunk_id)
    invalid["options"] = ["only", "three", "options"]  # violates 4-option rule
    valid = _mcq_question(chunk_id)
    fake_llm.responses.extend(
        [
            {"quiz_title": "Quiz", "questions": [invalid]},
            {"quiz_title": "Quiz", "questions": [valid]},
        ]
    )
    quiz = quiz_service.generate_quiz(
        workspace["workspace_id"], "supervised learning", 3, "mcq", "medium"
    )
    assert len(quiz.questions) == 1
    assert len(quiz.questions[0]["options"]) == 4


def test_repeatedly_invalid_output_raises_bounded_error(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    invalid = _mcq_question(chunk_id)
    invalid["correct_option"] = 9  # out of range
    fake_llm.responses.extend(
        [
            {"quiz_title": "Quiz", "questions": [invalid]},
            {"quiz_title": "Quiz", "questions": [invalid]},
        ]
    )
    with pytest.raises(LLMError):
        quiz_service.generate_quiz(
            workspace["workspace_id"], "supervised learning", 3, "mcq", "medium"
        )
    # Bounded: one initial attempt + one repair (llm_max_retries = 1).
    assert len(fake_llm.calls) == 2


# --------------------------------------------------------------------------
# Evaluation (TC-15, TC-16)
# --------------------------------------------------------------------------
def _generate_two_question_quiz(quiz_service, fake_llm, retriever, workspace):
    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {
            "quiz_title": "Grading Quiz",
            "questions": [_mcq_question(chunk_id), _short_question(chunk_id)],
        }
    )
    return quiz_service.generate_quiz(
        workspace["workspace_id"], "supervised learning", 5, "mixed", "medium"
    )


def test_evaluate_quiz_grades_mcq_and_short_answer(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    quiz = _generate_two_question_quiz(quiz_service, fake_llm, retriever, workspace)
    mcq_id, short_id = quiz.questions[0]["question_id"], quiz.questions[1]["question_id"]

    answers = {
        mcq_id: "0",       # correct option index
        short_id: "Atomicity means all statements succeed or roll back completely.",
    }
    result = quiz_service.evaluate_quiz(workspace["workspace_id"], quiz.quiz_id, answers)

    assert result.total_marks == 3  # 1 (MCQ) + 2 (short)
    assert result.obtained_marks == 3
    assert result.percent == 100.0
    assert result.attempt_id.startswith("attempt")

    # Persisted for the progress dashboard (FR-05).
    attempt = repo.get_attempt(result.attempt_id, workspace["workspace_id"])
    assert attempt is not None
    assert attempt["obtained_marks"] == 3
    responses = repo.get_attempt_responses(result.attempt_id)
    assert len(responses) == 2
    assert all(r["is_correct"] == 1 for r in responses)


def test_evaluate_quiz_accepts_mcq_option_letters(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    chunk_id = _chunk_id(retriever, workspace)
    fake_llm.responses.append(
        {"quiz_title": "Letter Quiz", "questions": [_mcq_question(chunk_id)]}
    )
    quiz = quiz_service.generate_quiz(
        workspace["workspace_id"], "supervised learning", 1, "mcq", "easy"
    )
    qid = quiz.questions[0]["question_id"]
    result = quiz_service.evaluate_quiz(workspace["workspace_id"], quiz.quiz_id, {qid: "A"})
    assert result.obtained_marks == 1.0
    assert result.percent == 100.0
    assert result.responses[0].is_correct is True


def test_partial_credit_and_wrong_answers(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    quiz = _generate_two_question_quiz(quiz_service, fake_llm, retriever, workspace)
    mcq_id, short_id = quiz.questions[0]["question_id"], quiz.questions[1]["question_id"]

    answers = {mcq_id: "1", short_id: "Atomicity is about roll back only."}
    result = quiz_service.evaluate_quiz(workspace["workspace_id"], quiz.quiz_id, answers)

    # MCQ wrong (0) + short partial: "roll back" keyword scaled to 1.2 of 2.
    assert result.obtained_marks == 1.2
    assert result.percent == 40.0
    mcq_response = result.responses[0]
    assert not mcq_response.is_correct
    assert "Incorrect" in mcq_response.feedback
    short_response = result.responses[1]
    assert short_response.marks_awarded == 1.2
    assert short_response.is_correct is False  # not full credit
    assert "Missing" in short_response.feedback


def test_unanswered_questions_score_zero(
    quiz_service, fake_llm, indexed_docs, retriever, workspace
):
    quiz = _generate_two_question_quiz(quiz_service, fake_llm, retriever, workspace)
    answers = {q["question_id"]: "" for q in quiz.questions}
    result = quiz_service.evaluate_quiz(workspace["workspace_id"], quiz.quiz_id, answers)
    assert result.obtained_marks == 0
    assert result.percent == 0.0
    assert all("Not answered" in r.feedback or "No answer" in r.feedback for r in result.responses)


def test_unknown_quiz_is_rejected(quiz_service, workspace):
    with pytest.raises(ValidationError):
        quiz_service.evaluate_quiz(workspace["workspace_id"], "quiz999", {})


def test_cross_workspace_evaluation_is_denied(
    quiz_service, fake_llm, indexed_docs, retriever, workspace, db
):
    from database import repository as repo2

    quiz = _generate_two_question_quiz(quiz_service, fake_llm, retriever, workspace)
    other = repo2.create_workspace("Intruder")
    with pytest.raises(ValidationError) as excinfo:
        quiz_service.evaluate_quiz(other["workspace_id"], quiz.quiz_id, {})
    assert excinfo.value.user_message == constants.ERROR_MESSAGES["unauthorized"]


# --------------------------------------------------------------------------
# Grading primitives (TC-16)
# --------------------------------------------------------------------------
def test_normalize_text_handles_case_and_punctuation():
    assert normalize_text("  Atomicity, means ALL-or-Nothing! ") == "atomicity means all or nothing"


def test_grade_short_answer_full_credit_via_expected_match():
    rubric = {"expected_answer": "The sky is blue", "keywords": []}
    marks, feedback, full = grade_short_answer("The sky is blue.", rubric, 2)
    assert marks == 2 and full
    assert "full marks" in feedback.lower()


def test_grade_short_answer_partial_via_keywords():
    rubric = {
        "expected_answer": "Atomicity and durability guarantee safety",
        "keywords": [
            {"keywords": ["atomicity"], "marks": 1},
            {"keywords": ["durability"], "marks": 1},
            {"keywords": ["isolation"], "marks": 1},
        ],
    }
    marks, feedback, full = grade_short_answer("It provides atomicity.", rubric, 3)
    assert marks == 1 and not full
    assert "Missing" in feedback and "durability" in feedback


def test_grade_short_answer_no_match():
    marks, feedback, full = grade_short_answer("completely unrelated", {
        "expected_answer": "x", "keywords": [{"keywords": ["atomic"], "marks": 1}]
    }, 1)
    assert marks == 0 and not full
    assert "No rubric points matched" in feedback


def test_grade_short_answer_empty_answer():
    marks, _, full = grade_short_answer("", {"expected_answer": "x", "keywords": []}, 2)
    assert marks == 0 and not full


def test_grade_short_answer_respects_word_boundaries():
    rubric = {
        "expected_answer": "art",
        "keywords": [{"keywords": ["art"], "marks": 1}],
    }
    # "cart" contains "art" but must not match the keyword.
    marks, _, _ = grade_short_answer("A shopping cart", rubric, 1)
    assert marks == 0


def test_grade_short_answer_marks_are_bounded_by_max():
    rubric = {
        "expected_answer": "answer",
        "keywords": [
            {"keywords": ["answer"], "marks": 5},
            {"keywords": ["answer"], "marks": 5},
        ],
    }
    marks, _, _ = grade_short_answer("answer", rubric, 2)
    assert marks <= 2


def test_normalize_rubric_scales_to_max_marks():
    rubric = {
        "expected_answer": "x",
        "keywords": [
            {"keywords": ["a"], "marks": 2},
            {"keywords": ["b"], "marks": 3},
        ],
    }
    normalized = normalize_rubric(rubric, 2)
    assert abs(sum(r["marks"] for r in normalized["keywords"]) - 2.0) < 0.05


def test_normalize_rubric_keeps_matching_sums():
    rubric = {
        "expected_answer": "x",
        "keywords": [
            {"keywords": ["a"], "marks": 1},
            {"keywords": ["b"], "marks": 1},
        ],
    }
    assert normalize_rubric(rubric, 2) == rubric
    assert normalize_rubric(None, 2) is None
    assert normalize_rubric({"expected_answer": "x", "keywords": []}, 2)["keywords"] == []
