"""Flashcard generation prompt (PRD section 6 - Task: Flashcards)."""
from __future__ import annotations

from prompts import grounding_rules, render_context


def system_prompt(max_words: int = 600) -> str:
    return (
        grounding_rules(max_words)
        + "\nJSON output schema for flashcards:\n"
        '{"flashcards": [{"id": "f1", "topic": "<topic>", "front": "<question or term>", '
        '"back": "<concise answer>", "source_ids": ["<chunk id from context>"]}]}\n\n'
        "FLASHCARD RULES:\n"
        "- One concept per card; the front must be a single question or term.\n"
        "- The back must be a short, precise answer (max ~60 words).\n"
        "- Cards must be unique: never repeat a front.\n"
        "- Only create cards that can be answered from the context blocks.\n"
        "- Return fewer cards if the context supports fewer, and an empty list "
        '{"flashcards": []} if it supports none.'
    )


def user_prompt(topic: str, count: int, passages) -> str:
    return (
        f"Create flashcards for a student.\n\nTOPIC: {topic}\n"
        f"NUMBER OF CARDS: {count}\n\nCONTEXT:\n{render_context(passages)}"
    )
