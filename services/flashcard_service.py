"""Flashcard generation and deck management (FR-04)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional

from config import Settings, get_settings
from database import repository as repo
from models.quiz import FlashcardsPayload
from prompts import flashcard as flashcard_prompt
from prompts import repair_note
from services.citation_validator import strip_unresolved_source_ids
from services.llm_service import LLMService, get_llm_service
from services.retriever import Retriever, get_retriever
from utils.error_handler import InsufficientEvidenceError
from utils.logger import get_logger
from utils.validators import validate_flashcard_count, validate_topic, validate_workspace_id

logger = get_logger("flashcard_service")


@dataclass
class GeneratedCards:
    topic: str
    cards: list[dict] = field(default_factory=list)


class FlashcardService:
    def __init__(
        self,
        retriever: Retriever | None = None,
        llm: LLMService | None = None,
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.retriever = retriever or get_retriever()
        self.llm = llm or get_llm_service()

    def generate_cards(
        self,
        workspace_id: str,
        topic: str,
        count: int,
        document_ids: Optional[Iterable[str]] = None,
    ) -> GeneratedCards:
        """Generate grounded flashcards and persist them to the deck."""
        validate_workspace_id(workspace_id)
        topic = validate_topic(topic)
        count = validate_flashcard_count(count)

        passages = self.retriever.retrieve(
            topic,
            workspace_id,
            document_ids=document_ids,
            top_k=self.settings.top_k_topic,
        )
        if not passages:
            raise InsufficientEvidenceError()

        system_prompt = flashcard_prompt.system_prompt(self.settings.max_answer_words)
        user_prompt = flashcard_prompt.user_prompt(topic, count, passages)
        payload = self.llm.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=self.settings.temperature_quiz,
            validator=FlashcardsPayload,
        )
        assert isinstance(payload, FlashcardsPayload)

        grounded = self._filter_grounded_cards(payload.flashcards, passages, count)
        if not grounded and payload.flashcards:
            # One bounded repair round so a citation-less first draft gets one chance to cite.
            repaired = self.llm.generate_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt
                + repair_note(
                    "Every flashcard must include source_ids containing chunk IDs that "
                    "literally appear in the <context> blocks."
                ),
                temperature=self.settings.temperature_quiz,
                validator=FlashcardsPayload,
                max_retries=0,
            )
            assert isinstance(repaired, FlashcardsPayload)
            grounded = self._filter_grounded_cards(repaired.flashcards, passages, count)

        if not grounded:
            raise InsufficientEvidenceError()

        topic_id = repo.get_or_create_topic(workspace_id, topic)
        saved: list[dict] = []
        for card, kept_ids in grounded:
            card_topic = (card.topic or topic).strip() or topic
            card_topic_id = (
                topic_id if card_topic.lower() == topic.lower()
                else repo.get_or_create_topic(workspace_id, card_topic)
            )
            flashcard_id = repo.add_flashcard(
                workspace_id=workspace_id,
                topic_id=card_topic_id,
                front_text=card.front,
                back_text=card.back,
                sources=kept_ids,
            )
            saved.append(
                {
                    "flashcard_id": flashcard_id,
                    "workspace_id": workspace_id,
                    "topic_id": card_topic_id,
                    "topic_name": card_topic,
                    "front_text": card.front,
                    "back_text": card.back,
                    "sources": kept_ids,
                }
            )

        return GeneratedCards(topic=topic, cards=saved)

    @staticmethod
    def _filter_grounded_cards(cards, passages, count: int) -> list[tuple]:
        """Keep unique cards backed by retrieved evidence, up to ``count``."""
        kept: list[tuple] = []
        seen_fronts: set[str] = set()
        for card in cards[:count]:
            kept_ids = strip_unresolved_source_ids(card.source_ids, passages)
            if not kept_ids:
                continue  # FR-06: no uncited cards
            front_key = card.front.lower()
            if front_key in seen_fronts:
                continue  # no duplicates
            seen_fronts.add(front_key)
            kept.append((card, kept_ids))
        return kept

    # -- deck browsing -------------------------------------------------
    def list_cards(
        self, workspace_id: str, topic_id: str | None = None
    ) -> list[dict]:
        validate_workspace_id(workspace_id)
        return repo.list_flashcards(workspace_id, topic_id)

    def delete_card(self, workspace_id: str, flashcard_id: str) -> bool:
        validate_workspace_id(workspace_id)
        return repo.delete_flashcard(flashcard_id, workspace_id)


def get_flashcard_service() -> FlashcardService:
    return FlashcardService()
