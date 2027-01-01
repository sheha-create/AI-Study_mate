"""RAG orchestration: retrieve -> ground -> generate -> validate citations.

Implements FR-02 (source-backed Q&A), FR-03 (learning outputs) and
FR-06 (grounding / abstention) as one pipeline shared by Ask AI,
Understand Concepts and Summaries & Revision.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Iterable, Optional

from config import Settings, get_settings
from models.response import ExplanationPayload, QAResponse, SummaryPayload
from prompts import explanation as explanation_prompt
from prompts import qa as qa_prompt
from prompts import repair_note
from prompts import summary as summary_prompt
from services.citation_validator import ResolvedSource, strip_unresolved_source_ids, validate_response
from services.llm_service import LLMService, get_llm_service
from services.retriever import Passage, Retriever, get_retriever
from utils import constants
from utils.error_handler import InsufficientEvidenceError, LLMError
from utils.logger import get_logger
from utils.validators import validate_query, validate_topic

logger = get_logger("rag_service")


@dataclass
class AnswerResult:
    """Final, UI-ready Q&A result."""

    response: QAResponse
    sources: list[ResolvedSource] = field(default_factory=list)
    elapsed_seconds: float = 0.0
    passage_count: int = 0

    @property
    def status(self) -> str:
        return self.response.status

    @property
    def answer(self) -> str:
        return self.response.answer

    @property
    def supported(self) -> bool:
        return self.response.status == constants.STATUS_SUPPORTED


class RAGService:
    """Single pipeline behind every document-grounded feature."""

    def __init__(
        self,
        retriever: Retriever | None = None,
        llm: LLMService | None = None,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.retriever = retriever or get_retriever()
        self.llm = llm or get_llm_service()

    # ------------------------------------------------------------------
    # Q&A
    # ------------------------------------------------------------------
    def answer_question(
        self,
        question: str,
        workspace_id: str,
        document_ids: Optional[Iterable[str]] = None,
    ) -> AnswerResult:
        """Answer a natural-language question with page-level citations."""
        clean_question = validate_query(question)
        started = time.perf_counter()

        passages = self.retriever.retrieve(
            clean_question,
            workspace_id,
            document_ids=document_ids,
            top_k=self.settings.top_k,
        )
        if not passages:
            return self._unsupported(started, passage_count=0)

        system_prompt = qa_prompt.system_prompt(self.settings.max_answer_words)
        user_prompt = qa_prompt.user_prompt(clean_question, passages)

        response = self.llm.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=self.settings.temperature_qa,
            validator=QAResponse,
        )
        final, resolved, invalid = validate_response(response, passages)

        if invalid:
            # One bounded repair attempt teaching the model the valid chunk IDs.
            repaired_prompt = user_prompt + repair_note(
                "Unknown source chunk id(s): "
                + ", ".join(invalid)
                + ". Only chunk IDs that literally appear in the <context> blocks "
                "may be cited."
            )
            retry = self.llm.generate_json(
                system_prompt=system_prompt,
                user_prompt=repaired_prompt,
                temperature=self.settings.temperature_qa,
                validator=QAResponse,
                max_retries=0,
            )
            final, resolved, _ = validate_response(retry, passages)

        return AnswerResult(
            response=final,
            sources=resolved,
            elapsed_seconds=time.perf_counter() - started,
            passage_count=len(passages),
        )

    def _unsupported(self, started: float, passage_count: int) -> AnswerResult:
        return AnswerResult(
            response=QAResponse(
                status=constants.STATUS_INSUFFICIENT_CONTEXT,
                answer=constants.FALLBACK_RESPONSE,
                sources=[],
            ),
            sources=[],
            elapsed_seconds=time.perf_counter() - started,
            passage_count=passage_count,
        )

    # ------------------------------------------------------------------
    # Learning outputs (explanations and summaries)
    # ------------------------------------------------------------------
    def _retrieve_for_topic(
        self, topic: str, workspace_id: str, document_ids: Optional[Iterable[str]]
    ) -> list[Passage]:
        clean_topic = validate_topic(topic)
        passages = self.retriever.retrieve(
            clean_topic,
            workspace_id,
            document_ids=document_ids,
            top_k=self.settings.top_k_topic,
        )
        if not passages:
            # FR-06 / TC-30: abstain on unsupported learning requests.
            raise InsufficientEvidenceError()
        return passages

    def _generate_grounded_learning_payload(
        self,
        clean_topic: str,
        passages: list[Passage],
        system_prompt: str,
        user_prompt: str,
        validator,
    ):
        """Generate an explanation/summary and enforce at least one valid citation."""
        payload = self.llm.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=self.settings.temperature_qa,
            validator=validator,
        )
        kept_ids = strip_unresolved_source_ids(payload.source_ids, passages)
        if not kept_ids:
            repaired_prompt = user_prompt + repair_note(
                "Include source_ids containing chunk IDs that literally appear in the "
                "<context> blocks. Uncited claims cannot be shown."
            )
            payload = self.llm.generate_json(
                system_prompt=system_prompt,
                user_prompt=repaired_prompt,
                temperature=self.settings.temperature_qa,
                validator=validator,
                max_retries=0,
            )
            kept_ids = strip_unresolved_source_ids(payload.source_ids, passages)
        if not kept_ids:
            raise InsufficientEvidenceError()
        return payload.model_copy(
            update={"topic": clean_topic, "source_ids": kept_ids}
        )

    def explain(
        self,
        topic: str,
        workspace_id: str,
        document_ids: Optional[Iterable[str]] = None,
    ) -> ExplanationPayload:
        clean_topic = validate_topic(topic)
        passages = self._retrieve_for_topic(clean_topic, workspace_id, document_ids)
        payload = self._generate_grounded_learning_payload(
            clean_topic=clean_topic,
            passages=passages,
            system_prompt=explanation_prompt.system_prompt(self.settings.max_answer_words),
            user_prompt=explanation_prompt.user_prompt(clean_topic, passages),
            validator=ExplanationPayload,
        )
        assert isinstance(payload, ExplanationPayload)
        return payload

    def summarize(
        self,
        topic: str,
        workspace_id: str,
        document_ids: Optional[Iterable[str]] = None,
    ) -> SummaryPayload:
        clean_topic = validate_topic(topic)
        passages = self._retrieve_for_topic(clean_topic, workspace_id, document_ids)
        payload = self._generate_grounded_learning_payload(
            clean_topic=clean_topic,
            passages=passages,
            system_prompt=summary_prompt.system_prompt(self.settings.max_answer_words),
            user_prompt=summary_prompt.user_prompt(clean_topic, passages),
            validator=SummaryPayload,
        )
        assert isinstance(payload, SummaryPayload)
        return payload


def get_rag_service() -> RAGService:
    """Default RAG service wired to the singletons."""
    return RAGService()
