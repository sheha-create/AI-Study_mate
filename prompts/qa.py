"""Q&A prompt (PRD section 6 - Task: Q&A)."""
from __future__ import annotations

from prompts import grounding_rules, render_context
from utils import constants


def system_prompt(max_words: int = 600) -> str:
    return (
        grounding_rules(max_words)
        + '\nJSON output schema for Q&A: {"status": "supported" | "insufficient_context", '
        '"answer": "<answer text>", "sources": [{"chunk_id": "<chunk id from context>"}]}.\n'
        'When status is "insufficient_context", answer must be the fallback sentence and '
        '"sources" must be an empty array.'
    )


def user_prompt(question: str, passages) -> str:
    return (
        "Answer the student's question using only the context blocks.\n\n"
        f"STUDENT QUESTION:\n{question}\n\n"
        f"CONTEXT:\n{render_context(passages)}"
    )


def unsupported_user_prompt(question: str) -> str:
    """Used when there is no document evidence at all (no LLM call needed)."""
    return question
