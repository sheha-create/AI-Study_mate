"""Quiz generation and evaluation (FR-04) with PRD section 7 scoring rules.

* MCQs are graded deterministically against the stored key.
* Short answers use the expected answer plus an explicit keyword rubric with
  bounded marks; rubric rows are normalised so they sum to the question's
  max_marks.
* Every attempt and response is persisted for the progress dashboard.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

from config import Settings, get_settings
from database import repository as repo
from models.quiz import QuestionPayload, QuizPayload
from prompts import quiz as quiz_prompt
from prompts import repair_note
from services.citation_validator import strip_unresolved_source_ids
from services.llm_service import LLMService, get_llm_service
from services.retriever import Retriever, get_retriever
from utils import constants
from utils.error_handler import InsufficientEvidenceError, ValidationError
from utils.logger import get_logger
from utils.validators import validate_generation_params, validate_workspace_id

logger = get_logger("quiz_service")

OPTION_LETTERS = ("A", "B", "C", "D")


# --------------------------------------------------------------------------
# Grading helpers (deterministic, unit-tested)
# --------------------------------------------------------------------------
def normalize_text(text: str | None) -> str:
    """Lowercase, drop punctuation, collapse whitespace - for fair comparison."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _contains_word(haystack: str, needle: str) -> bool:
    """Word-boundary match of ``needle`` inside normalized ``haystack``."""
    if not needle or not haystack:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", haystack) is not None


def normalize_rubric(rubric: dict | None, max_marks: float) -> dict | None:
    """Scale rubric keyword marks so they sum to max_marks."""
    if not rubric:
        return rubric
    rows = rubric.get("keywords") or []
    if not rows:
        return rubric
    try:
        marks = [float(row.get("marks", 0)) for row in rows]
    except (TypeError, ValueError):
        return rubric
    total = sum(marks)
    if total <= 0:
        return rubric
    if abs(total - max_marks) < 1e-9:
        return rubric
    factor = max_marks / total
    scaled = [max(round(m * factor, 2), 0.01) for m in marks]
    diff = round(max_marks - sum(scaled), 2)
    largest = max(range(len(scaled)), key=lambda i: scaled[i])
    scaled[largest] = max(round(scaled[largest] + diff, 2), 0.01)
    new_rows = [
        {**row, "marks": value} for row, value in zip(rows, scaled)
    ]
    return {**rubric, "keywords": new_rows}


def grade_short_answer(
    student_answer: str | None, rubric: dict | None, max_marks: float
) -> tuple[float, str, bool]:
    """Grade a short answer against expected answer + keyword rubric.

    Returns ``(marks_awarded, feedback, full_credit)``. Marks are bounded by
    ``max_marks`` (PRD: "bounded marks").
    """
    rubric = rubric or {}
    expected = normalize_text(rubric.get("expected_answer", ""))
    rows = rubric.get("keywords") or []
    student = normalize_text(student_answer)

    if not student:
        return 0.0, "No answer provided.", False

    if expected and _contains_word(student, expected):
        return float(max_marks), "Correct - full marks.", True

    matched: list[str] = []
    awarded = 0.0
    for row in rows:
        keywords = [normalize_text(k) for k in row.get("keywords", [])]
        keywords = [k for k in keywords if k]
        if keywords and any(_contains_word(student, k) for k in keywords):
            try:
                awarded += float(row.get("marks", 0))
            except (TypeError, ValueError):
                continue
            matched.append(keywords[0])

    awarded = min(round(awarded, 2), float(max_marks))
    full_credit = awarded >= float(max_marks) - 1e-9

    if awarded <= 0:
        feedback = "No rubric points matched."
        if expected:
            feedback += f" Expected answer: {rubric.get('expected_answer')}."
        return 0.0, feedback, False

    feedback = f"Awarded {awarded:g} of {max_marks:g} marks."
    feedback += f" Matched: {', '.join(matched)}."
    missing = []
    for row in rows:
        first = (row.get("keywords") or ["?"])[0]
        if first not in matched:
            missing.append(str(first))
    if missing:
        feedback += f" Missing: {', '.join(missing)}."
    return awarded, feedback, full_credit


# --------------------------------------------------------------------------
# Result containers
# --------------------------------------------------------------------------
@dataclass
class GeneratedQuiz:
    quiz_id: str
    title: str
    difficulty: str
    questions: list[dict] = field(default_factory=list)


@dataclass
class GradedResponse:
    question_id: str
    question_text: str
    question_type: str
    options: list[str] | None
    student_answer: str
    correct_display: str
    marks_awarded: float
    max_marks: float
    is_correct: bool
    feedback: str
    explanation: str
    topic_name: str | None
    sources: list[str]


@dataclass
class AttemptResult:
    attempt_id: str
    quiz_id: str
    total_marks: float
    obtained_marks: float
    percent: float
    responses: list[GradedResponse] = field(default_factory=list)


# --------------------------------------------------------------------------
# Service
# --------------------------------------------------------------------------
class QuizService:
    def __init__(
        self,
        retriever: Retriever | None = None,
        llm: LLMService | None = None,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.retriever = retriever or get_retriever()
        self.llm = llm or get_llm_service()

    # -- generation ----------------------------------------------------
    def generate_quiz(
        self,
        workspace_id: str,
        topic: str,
        count: int,
        question_type: str,
        difficulty: str,
        document_ids: Optional[Iterable[str]] = None,
    ) -> GeneratedQuiz:
        """Generate, validate and persist a grounded quiz."""
        validate_workspace_id(workspace_id)
        topic, count, question_type, difficulty = validate_generation_params(
            topic, count, question_type, difficulty
        )

        passages = self.retriever.retrieve(
            topic,
            workspace_id,
            document_ids=document_ids,
            top_k=self.settings.top_k_topic,
        )
        if not passages:
            raise InsufficientEvidenceError()

        system_prompt = quiz_prompt.system_prompt(self.settings.max_answer_words)
        user_prompt = quiz_prompt.user_prompt(topic, count, question_type, difficulty, passages)

        payload = self.llm.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=self.settings.temperature_quiz,
            validator=QuizPayload,
        )
        assert isinstance(payload, QuizPayload)
        payload = self._ground_questions(payload, passages, system_prompt, user_prompt)

        questions = self._persist(workspace_id, payload, topic, difficulty, count)
        return GeneratedQuiz(
            quiz_id=questions[0]["quiz_id"] if questions else "",
            title=payload.quiz_title,
            difficulty=difficulty,
            questions=questions,
        )

    def _ground_questions(
        self, payload: QuizPayload, passages, system_prompt: str, user_prompt: str
    ) -> QuizPayload:
        """Keep only questions backed by retrieved evidence, within count."""
        grounded = []
        for question in payload.questions:
            kept_ids = strip_unresolved_source_ids(question.source_ids, passages)
            if kept_ids:
                grounded.append(question.model_copy(update={"source_ids": kept_ids}))

        if not grounded and payload.questions:
            # One bounded repair: teach the model it must cite context chunk IDs.
            repaired = self.llm.generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt
                + repair_note(
                    "Every question must include source_ids containing chunk IDs that "
                    "literally appear in the context blocks."
                ),
                temperature=self.settings.temperature_quiz,
                validator=QuizPayload,
                max_retries=0,
            )
            assert isinstance(repaired, QuizPayload)
            for question in repaired.questions:
                kept_ids = strip_unresolved_source_ids(question.source_ids, passages)
                if kept_ids:
                    grounded.append(question.model_copy(update={"source_ids": kept_ids}))

        if not grounded:
            raise InsufficientEvidenceError()
        return payload.model_copy(update={"questions": grounded})

    def _persist(
        self, workspace_id: str, payload: QuizPayload, topic: str, difficulty: str, count: int
    ) -> list[dict]:
        questions = payload.questions[:count]
        quiz_id = repo.create_quiz(workspace_id, payload.quiz_title, difficulty)
        for question in questions:
            topic_id = repo.get_or_create_topic(workspace_id, question.topic or topic)
            if question.type == constants.QUESTION_TYPE_MCQ:
                correct_answer = str(question.correct_option)
                rubric = None
            else:
                correct_answer = (question.expected_answer or "").strip()
                rubric = normalize_rubric(
                    question.rubric.model_dump() if question.rubric else None,
                    question.max_marks,
                )
            repo.add_question(
                quiz_id=quiz_id,
                topic_id=topic_id,
                question_type=question.type,
                question_text=question.text,
                options=question.options,
                correct_answer=correct_answer,
                rubric=rubric,
                explanation=question.explanation,
                sources=question.source_ids,
                max_marks=question.max_marks,
            )
        rows = repo.get_quiz_questions(quiz_id, workspace_id)
        for row in rows:
            row["quiz_id"] = quiz_id
        return rows

    # -- evaluation ----------------------------------------------------
    def evaluate_quiz(
        self,
        workspace_id: str,
        quiz_id: str,
        answers: dict[str, str | None],
    ) -> AttemptResult:
        """Grade submitted answers and persist the attempt (FR-05)."""
        validate_workspace_id(workspace_id)
        quiz = repo.get_quiz(quiz_id, workspace_id)
        if quiz is None:
            raise ValidationError(constants.ERROR_MESSAGES["unauthorized"])
        questions = repo.get_quiz_questions(quiz_id, workspace_id)
        if not questions:
            raise ValidationError("This quiz has no questions to grade.")

        graded: list[GradedResponse] = []
        total_marks = 0.0
        obtained_marks = 0.0

        for question in questions:
            question_id = question["question_id"]
            student = (answers.get(question_id) or "").strip()
            max_marks = float(question["max_marks"])
            total_marks += max_marks

            if question["question_type"] == constants.QUESTION_TYPE_MCQ:
                graded_response = self._grade_mcq(question, student, max_marks)
            else:
                graded_response = self._grade_short(question, student, max_marks)

            obtained_marks += graded_response.marks_awarded
            graded.append(graded_response)

        obtained_marks = round(obtained_marks, 2)
        attempt_id = repo.create_attempt(
            workspace_id, quiz_id, round(total_marks, 2), obtained_marks
        )
        for response in graded:
            repo.add_response(
                attempt_id=attempt_id,
                question_id=response.question_id,
                student_answer=response.student_answer or None,
                is_correct=response.is_correct,
                marks_awarded=response.marks_awarded,
                feedback=response.feedback,
            )

        percent = round(obtained_marks / total_marks * 100, 1) if total_marks else 0.0
        return AttemptResult(
            attempt_id=attempt_id,
            quiz_id=quiz_id,
            total_marks=round(total_marks, 2),
            obtained_marks=obtained_marks,
            percent=percent,
            responses=graded,
        )

    @staticmethod
    def _grade_mcq(question: dict, student: str, max_marks: float) -> GradedResponse:
        options = question.get("options") or []
        try:
            correct_index = int(question["correct_answer"])
        except (TypeError, ValueError):
            correct_index = -1
        correct_letter = (
            OPTION_LETTERS[correct_index]
            if 0 <= correct_index < len(OPTION_LETTERS)
            else "?"
        )
        correct_text = options[correct_index] if 0 <= correct_index < len(options) else ""

        chosen_index: int | None = None
        if student:
            upper = student.strip().upper()
            if upper in OPTION_LETTERS:
                chosen_index = OPTION_LETTERS.index(upper)
            else:
                try:
                    chosen_index = int(student)
                except ValueError:
                    chosen_index = None

        is_correct = chosen_index is not None and chosen_index == correct_index
        marks = max_marks if is_correct else 0.0

        if not student:
            feedback = "Not answered."
        elif is_correct:
            feedback = "Correct."
        else:
            feedback = f"Incorrect. Correct option: {correct_letter}."
        if question.get("explanation"):
            feedback = f"{feedback} {question['explanation']}".strip()

        return GradedResponse(
            question_id=question["question_id"],
            question_text=question["question_text"],
            question_type=question["question_type"],
            options=options,
            student_answer=student,
            correct_display=f"{correct_letter}. {correct_text}".strip(),
            marks_awarded=marks,
            max_marks=max_marks,
            is_correct=is_correct,
            feedback=feedback,
            explanation=question.get("explanation") or "",
            topic_name=question.get("topic_name"),
            sources=question.get("sources") or [],
        )

    @staticmethod
    def _grade_short(question: dict, student: str, max_marks: float) -> GradedResponse:
        rubric = question.get("rubric") or {}
        marks, feedback, full_credit = grade_short_answer(student, rubric, max_marks)
        if question.get("explanation"):
            feedback = f"{feedback} {question['explanation']}".strip()
        expected = rubric.get("expected_answer") or question.get("correct_answer") or ""
        return GradedResponse(
            question_id=question["question_id"],
            question_text=question["question_text"],
            question_type=question["question_type"],
            options=None,
            student_answer=student,
            correct_display=expected,
            marks_awarded=marks,
            max_marks=max_marks,
            is_correct=full_credit,
            feedback=feedback,
            explanation=question.get("explanation") or "",
            topic_name=question.get("topic_name"),
            sources=question.get("sources") or [],
        )


def get_quiz_service() -> QuizService:
    return QuizService()
