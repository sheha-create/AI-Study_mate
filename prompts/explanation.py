"""Explanation prompt (PRD section 6 - Task: Explanation)."""
from __future__ import annotations

from prompts import grounding_rules, render_context


def system_prompt(max_words: int = 600) -> str:
    return (
        grounding_rules(max_words)
        + "\nJSON output schema for Explanation:\n"
        '{"topic": "<topic>", "simple_explanation": "<simple, student-friendly explanation>", '
        '"definitions": [{"term": "<term>", "meaning": "<meaning>"}], '
        '"examples": [{"title": "<title>", "description": "<description>", '
        '"illustrative": true|false}], "source_ids": ["<chunk id from context>"]}.\n'
        "Explain the topic simply with an analogy where helpful. Include 2-6 definitions "
        "and 1-3 examples. Set illustrative=false only for examples taken verbatim from "
        "the context; set illustrative=true for examples you construct yourself."
    )


def user_prompt(topic: str, passages) -> str:
    return (
        f"Explain this topic to a student using only the context blocks.\n\nTOPIC: {topic}\n\n"
        f"CONTEXT:\n{render_context(passages)}"
    )
