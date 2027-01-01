"""Data access layer.

Every workspace-scoped function filters by ``workspace_id`` so that one
workspace can never read or modify another workspace's data (PRD section 9).
All SQL uses parameterized queries.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from database.db_connection import next_id, read_connection, transaction
from utils.error_handler import DatabaseError

DEFAULT_WORKSPACE_NAME = "My Study Workspace"


# --------------------------------------------------------------------------
# Workspaces
# --------------------------------------------------------------------------
def get_or_create_default_workspace() -> dict:
    """Return the default workspace, creating it on first run."""
    with transaction() as conn:
        row = conn.execute(
            "SELECT * FROM workspaces ORDER BY created_at LIMIT 1"
        ).fetchone()
        if row:
            return dict(row)
        workspace_id = next_id("workspace", conn=conn)
        conn.execute(
            "INSERT INTO workspaces(workspace_id, name) VALUES(?, ?)",
            (workspace_id, DEFAULT_WORKSPACE_NAME),
        )
        return {
            "workspace_id": workspace_id,
            "name": DEFAULT_WORKSPACE_NAME,
            "created_at": "",
        }


def create_workspace(name: str) -> dict:
    """Create an additional workspace (used to prove isolation)."""
    with transaction() as conn:
        workspace_id = next_id("workspace", conn=conn)
        conn.execute(
            "INSERT INTO workspaces(workspace_id, name) VALUES(?, ?)",
            (workspace_id, name),
        )
        return {"workspace_id": workspace_id, "name": name, "created_at": ""}


def get_workspace(workspace_id: str) -> Optional[dict]:
    with read_connection() as conn:
        row = conn.execute(
            "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
        ).fetchone()
        return dict(row) if row else None


def list_workspaces() -> list[dict]:
    with read_connection() as conn:
        rows = conn.execute("SELECT * FROM workspaces ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]


# --------------------------------------------------------------------------
# Documents
# --------------------------------------------------------------------------
def add_document(
    workspace_id: str,
    file_name: str,
    file_hash: str,
    total_pages: int,
    status: str,
) -> dict:
    try:
        with transaction() as conn:
            document_id = next_id("doc", conn=conn)
            conn.execute(
                "INSERT INTO documents(document_id, workspace_id, file_name, file_hash,"
                " total_pages, status) VALUES(?, ?, ?, ?, ?, ?)",
                (document_id, workspace_id, file_name, file_hash, total_pages, status),
            )
            row = conn.execute(
                "SELECT * FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
            return dict(row)
    except sqlite3.Error as exc:
        raise DatabaseError(cause=exc) from exc


def get_document(document_id: str, workspace_id: str | None = None) -> Optional[dict]:
    query = "SELECT * FROM documents WHERE document_id = ?"
    params: list[Any] = [document_id]
    if workspace_id is not None:
        query += " AND workspace_id = ?"
        params.append(workspace_id)
    with read_connection() as conn:
        row = conn.execute(query, params).fetchone()
        return dict(row) if row else None


def get_document_by_hash(workspace_id: str, file_hash: str) -> Optional[dict]:
    with read_connection() as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE workspace_id = ? AND file_hash = ?",
            (workspace_id, file_hash),
        ).fetchone()
        return dict(row) if row else None


def list_documents(workspace_id: str, status: str | None = None) -> list[dict]:
    query = "SELECT * FROM documents WHERE workspace_id = ?"
    params: list[Any] = [workspace_id]
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY uploaded_at DESC, document_id DESC"
    with read_connection() as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def update_document_status(document_id: str, status: str, workspace_id: str | None = None) -> None:
    query = "UPDATE documents SET status = ? WHERE document_id = ?"
    params: list[Any] = [status, document_id]
    if workspace_id is not None:
        query += " AND workspace_id = ?"
        params.append(workspace_id)
    with transaction() as conn:
        conn.execute(query, params)


def update_document_pages(
    document_id: str, total_pages: int, workspace_id: str | None = None
) -> None:
    query = "UPDATE documents SET total_pages = ? WHERE document_id = ?"
    params: list[Any] = [total_pages, document_id]
    if workspace_id is not None:
        query += " AND workspace_id = ?"
        params.append(workspace_id)
    with transaction() as conn:
        conn.execute(query, params)


def delete_document(document_id: str, workspace_id: str) -> bool:
    """Remove the document row (vectors and file are removed by the caller)."""
    with transaction() as conn:
        cursor = conn.execute(
            "DELETE FROM documents WHERE document_id = ? AND workspace_id = ?",
            (document_id, workspace_id),
        )
        return cursor.rowcount > 0


# --------------------------------------------------------------------------
# Topics
# --------------------------------------------------------------------------
def get_or_create_topic(workspace_id: str, topic_name: str) -> str:
    normalized = topic_name.strip()
    with transaction() as conn:
        row = conn.execute(
            "SELECT topic_id FROM topics WHERE workspace_id = ? AND topic_name = ?",
            (workspace_id, normalized),
        ).fetchone()
        if row:
            return row["topic_id"]
        topic_id = next_id("topic", conn=conn)
        conn.execute(
            "INSERT INTO topics(topic_id, workspace_id, topic_name) VALUES(?, ?, ?)",
            (topic_id, workspace_id, normalized),
        )
        return topic_id


def get_topic_name(topic_id: str | None) -> str | None:
    if not topic_id:
        return None
    with read_connection() as conn:
        row = conn.execute(
            "SELECT topic_name FROM topics WHERE topic_id = ?", (topic_id,)
        ).fetchone()
        return row["topic_name"] if row else None


def list_topics(workspace_id: str) -> list[dict]:
    with read_connection() as conn:
        rows = conn.execute(
            "SELECT topic_id, topic_name FROM topics WHERE workspace_id = ?"
            " ORDER BY topic_name",
            (workspace_id,),
        ).fetchall()
        return [dict(r) for r in rows]


# --------------------------------------------------------------------------
# Quizzes and questions
# --------------------------------------------------------------------------
def create_quiz(workspace_id: str, title: str, difficulty: str) -> str:
    with transaction() as conn:
        quiz_id = next_id("quiz", conn=conn)
        conn.execute(
            "INSERT INTO quizzes(quiz_id, workspace_id, title, difficulty) VALUES(?, ?, ?, ?)",
            (quiz_id, workspace_id, title, difficulty),
        )
        return quiz_id


def get_quiz(quiz_id: str, workspace_id: str | None = None) -> Optional[dict]:
    query = "SELECT * FROM quizzes WHERE quiz_id = ?"
    params: list[Any] = [quiz_id]
    if workspace_id is not None:
        query += " AND workspace_id = ?"
        params.append(workspace_id)
    with read_connection() as conn:
        row = conn.execute(query, params).fetchone()
        return dict(row) if row else None


def list_quizzes(workspace_id: str) -> list[dict]:
    with read_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM quizzes WHERE workspace_id = ? ORDER BY created_at DESC",
            (workspace_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def add_question(
    quiz_id: str,
    topic_id: str | None,
    question_type: str,
    question_text: str,
    options: list[str] | None,
    correct_answer: str | None,
    rubric: dict | None,
    explanation: str,
    sources: list[str],
    max_marks: float,
) -> str:
    with transaction() as conn:
        question_id = next_id("q", conn=conn)
        conn.execute(
            "INSERT INTO questions(question_id, quiz_id, topic_id, question_type,"
            " question_text, options_json, correct_answer, rubric_json, explanation,"
            " sources_json, max_marks) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                question_id,
                quiz_id,
                topic_id,
                question_type,
                question_text,
                json.dumps(options) if options is not None else None,
                correct_answer,
                json.dumps(rubric) if rubric is not None else None,
                explanation,
                json.dumps(sources),
                max_marks,
            ),
        )
        return question_id


def get_quiz_questions(quiz_id: str, workspace_id: str | None = None) -> list[dict]:
    """Questions of a quiz in insertion order, with topic names resolved."""
    query = (
        "SELECT q.*, t.topic_name FROM questions q"
        " JOIN quizzes z ON z.quiz_id = q.quiz_id"
        " LEFT JOIN topics t ON t.topic_id = q.topic_id"
        " WHERE q.quiz_id = ?"
    )
    params: list[Any] = [quiz_id]
    if workspace_id is not None:
        query += " AND z.workspace_id = ?"
        params.append(workspace_id)
    query += " ORDER BY q.rowid"
    with read_connection() as conn:
        rows = conn.execute(query, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["options"] = json.loads(item.pop("options_json") or "null")
            item["rubric"] = json.loads(item.pop("rubric_json") or "null")
            item["sources"] = json.loads(item.pop("sources_json") or "[]")
            result.append(item)
        return result


# --------------------------------------------------------------------------
# Attempts and responses
# --------------------------------------------------------------------------
def create_attempt(
    workspace_id: str, quiz_id: str, total_marks: float, obtained_marks: float
) -> str:
    with transaction() as conn:
        attempt_id = next_id("attempt", conn=conn)
        conn.execute(
            "INSERT INTO quiz_attempts(attempt_id, quiz_id, workspace_id, total_marks,"
            " obtained_marks) VALUES(?, ?, ?, ?, ?)",
            (attempt_id, quiz_id, workspace_id, total_marks, obtained_marks),
        )
        return attempt_id


def add_response(
    attempt_id: str,
    question_id: str,
    student_answer: str | None,
    is_correct: bool,
    marks_awarded: float,
    feedback: str,
) -> str:
    with transaction() as conn:
        response_id = next_id("resp", conn=conn)
        conn.execute(
            "INSERT INTO quiz_responses(response_id, attempt_id, question_id,"
            " student_answer, is_correct, marks_awarded, feedback) VALUES(?, ?, ?, ?, ?, ?, ?)",
            (
                response_id,
                attempt_id,
                question_id,
                student_answer,
                1 if is_correct else 0,
                marks_awarded,
                feedback,
            ),
        )
        return response_id


def get_attempt(attempt_id: str, workspace_id: str | None = None) -> Optional[dict]:
    query = (
        "SELECT a.*, z.title AS quiz_title, z.difficulty FROM quiz_attempts a"
        " JOIN quizzes z ON z.quiz_id = a.quiz_id WHERE a.attempt_id = ?"
    )
    params: list[Any] = [attempt_id]
    if workspace_id is not None:
        query += " AND a.workspace_id = ?"
        params.append(workspace_id)
    with read_connection() as conn:
        row = conn.execute(query, params).fetchone()
        return dict(row) if row else None


def get_attempt_responses(attempt_id: str) -> list[dict]:
    with read_connection() as conn:
        rows = conn.execute(
            "SELECT r.*, q.question_text, q.question_type, q.options_json,"
            " q.correct_answer, q.explanation, q.max_marks, t.topic_name"
            " FROM quiz_responses r"
            " JOIN questions q ON q.question_id = r.question_id"
            " LEFT JOIN topics t ON t.topic_id = q.topic_id"
            " WHERE r.attempt_id = ? ORDER BY r.rowid",
            (attempt_id,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["options"] = json.loads(item.pop("options_json") or "null")
            result.append(item)
        return result


def list_attempts(workspace_id: str, limit: int = 100) -> list[dict]:
    with read_connection() as conn:
        rows = conn.execute(
            "SELECT a.attempt_id, a.quiz_id, a.total_marks, a.obtained_marks,"
            " a.completed_at, z.title AS quiz_title, z.difficulty"
            " FROM quiz_attempts a JOIN quizzes z ON z.quiz_id = a.quiz_id"
            " WHERE a.workspace_id = ? ORDER BY a.completed_at DESC, a.rowid DESC LIMIT ?",
            (workspace_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


# --------------------------------------------------------------------------
# Flashcards
# --------------------------------------------------------------------------
def add_flashcard(
    workspace_id: str,
    topic_id: str | None,
    front_text: str,
    back_text: str,
    sources: list[str],
) -> str:
    with transaction() as conn:
        flashcard_id = next_id("card", conn=conn)
        conn.execute(
            "INSERT INTO flashcards(flashcard_id, workspace_id, topic_id, front_text,"
            " back_text, sources_json) VALUES(?, ?, ?, ?, ?, ?)",
            (
                flashcard_id,
                workspace_id,
                topic_id,
                front_text,
                back_text,
                json.dumps(sources),
            ),
        )
        return flashcard_id


def list_flashcards(workspace_id: str, topic_id: str | None = None) -> list[dict]:
    query = (
        "SELECT f.*, t.topic_name FROM flashcards f"
        " LEFT JOIN topics t ON t.topic_id = f.topic_id"
        " WHERE f.workspace_id = ?"
    )
    params: list[Any] = [workspace_id]
    if topic_id:
        query += " AND f.topic_id = ?"
        params.append(topic_id)
    query += " ORDER BY f.created_at DESC, f.rowid DESC"
    with read_connection() as conn:
        rows = conn.execute(query, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["sources"] = json.loads(item.pop("sources_json") or "[]")
            result.append(item)
        return result


def delete_flashcard(flashcard_id: str, workspace_id: str) -> bool:
    with transaction() as conn:
        cursor = conn.execute(
            "DELETE FROM flashcards WHERE flashcard_id = ? AND workspace_id = ?",
            (flashcard_id, workspace_id),
        )
        return cursor.rowcount > 0


# --------------------------------------------------------------------------
# Progress statistics (calculated from stored responses, PRD section 7)
# --------------------------------------------------------------------------
def topic_stats(workspace_id: str) -> list[dict]:
    """Per-topic accuracy computed from quiz_responses, not redundant totals."""
    with read_connection() as conn:
        rows = conn.execute(
            "SELECT COALESCE(t.topic_name, 'General') AS topic_name,"
            " COUNT(r.response_id) AS answered,"
            " COALESCE(SUM(r.marks_awarded), 0) AS obtained,"
            " COALESCE(SUM(q.max_marks), 0) AS total_max"
            " FROM quiz_responses r"
            " JOIN quiz_attempts a ON a.attempt_id = r.attempt_id"
            " JOIN questions q ON q.question_id = r.question_id"
            " LEFT JOIN topics t ON t.topic_id = q.topic_id"
            " WHERE a.workspace_id = ?"
            " GROUP BY q.topic_id, t.topic_name"
            " ORDER BY topic_name",
            (workspace_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def overall_stats(workspace_id: str) -> dict:
    with read_connection() as conn:
        attempts = conn.execute(
            "SELECT COUNT(*) AS attempts,"
            " COALESCE(SUM(total_marks), 0) AS total_max,"
            " COALESCE(SUM(obtained_marks), 0) AS obtained"
            " FROM quiz_attempts WHERE workspace_id = ?",
            (workspace_id,),
        ).fetchone()
        answered = conn.execute(
            "SELECT COUNT(*) AS answered,"
            " COALESCE(SUM(r.marks_awarded), 0) AS obtained,"
            " COALESCE(SUM(q.max_marks), 0) AS total_max,"
            " COALESCE(SUM(CASE WHEN r.is_correct = 1 THEN 1 ELSE 0 END), 0) AS full_credit"
            " FROM quiz_responses r"
            " JOIN quiz_attempts a ON a.attempt_id = r.attempt_id"
            " JOIN questions q ON q.question_id = r.question_id"
            " WHERE a.workspace_id = ?",
            (workspace_id,),
        ).fetchone()
        return {**dict(attempts), **{f"answered_{k}": v for k, v in dict(answered).items()}}


def topic_answered_counts(workspace_id: str) -> dict[str, int]:
    """Number of answered questions per topic (for the limited-evidence rule)."""
    return {
        row["topic_name"]: row["answered"]
        for row in topic_stats(workspace_id)
    }
