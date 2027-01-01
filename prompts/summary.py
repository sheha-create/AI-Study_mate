"""Summary / revision prompt (PRD section 6 - Task: Summary)."""
from __future__ import annotations

from prompts import grounding_rules, render_context


def system_prompt(max_words: int = 600) -> str:
    return (
        grounding_rules(max_words)
        + "\nJSON output schema for Summary:\n"
        '{"topic": "<topic>", "overview": "<2-4 sentence overview>", '
        '"key_concepts": ["<concept>", "..."], '
        '"definitions": [{"term": "<term>", "meaning": "<meaning>"}], '
        '"revision_points": ["<short revision point>", "..."], '
        '"examples": [{"title": "<title>", "description": "<description>", '
        '"illustrative": true|false}], "source_ids": ["<chunk id from context>"]}.\n'
        "Provide 4-8 key concepts, 3-8 concise revision points suitable for quick "
        "revision, and 1-3 examples (mark constructed examples illustrative=true)."
    )


def user_prompt(topic: str, passages) -> str:
    return (
        "Create a revision summary of this topic using only the context blocks.\n\n"
        f"TOPIC: {topic}\n\nCONTEXT:\n{render_context(passages)}"
    )
