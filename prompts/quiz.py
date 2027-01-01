"""Quiz generation prompt (PRD section 6 - Task: Quiz)."""
from __future__ import annotations

from prompts import grounding_rules, render_context


def system_prompt(max_words: int = 600) -> str:
    return (
        grounding_rules(max_words)
        + "\nJSON output schema for a quiz:\n"
        '{"quiz_title": "<title>", "questions": [\n'
        '  {"id": "q1", "topic": "<topic>", "type": "mcq", "text": "<question>", '
        '"options": ["<A>", "<B>", "<C>", "<D>"], "correct_option": 0, '
        '"explanation": "<why this is correct>", "max_marks": 1, '
        '"source_ids": ["<chunk id from context>"]},\n'
        '  {"id": "q2", "topic": "<topic>", "type": "short_answer", "text": "<question>", '
        '"expected_answer": "<model answer>", '
        '"rubric": {"expected_answer": "<model answer>", "keywords": '
        '[{"keywords": ["<keyword or synonym>"], "marks": 1}]}, '
        '"explanation": "<explanation>", "max_marks": 2, '
        '"source_ids": ["<chunk id from context>"]}\n'
        "]}\n\n"
        "QUIZ RULES:\n"
        "- Only create questions that can be answered from the context blocks.\n"
        "- MCQ: exactly four DISTINCT options and exactly one correct option "
        "(correct_option is its 0-based index 0-3). max_marks is 1.\n"
        "- Short answer: provide expected_answer plus a rubric whose keyword rows "
        "sum exactly to max_marks (1-3 marks).\n"
        "- Use unique question ids (q1, q2, ...).\n"
        "- difficulty and style must match the requested difficulty.\n"
        "- If the context supports fewer questions than requested, return fewer.\n"
        "- If the context supports no valid question, return "
        '{"quiz_title": "<topic>", "questions": []}.'
    )


def user_prompt(topic: str, count: int, question_type: str, difficulty: str, passages) -> str:
    type_label = {
        "mcq": "multiple choice (MCQ) only",
        "short_answer": "short answer only",
        "mixed": "a mix of multiple choice (MCQ) and short answer",
    }.get(question_type, question_type)
    return (
        f"Create a quiz for a student.\n\nTOPIC: {topic}\n"
        f"NUMBER OF QUESTIONS: {count}\n"
        f"QUESTION TYPE: {type_label}\n"
        f"DIFFICULTY: {difficulty}\n\n"
        f"CONTEXT:\n{render_context(passages)}"
    )
