"""TC-20 to TC-23: progress persistence, analytics, weak topics, recommendations."""
from __future__ import annotations

from database import repository as repo
from database.db_connection import transaction
from services.progress_service import ProgressService


def _seed_attempt(workspace_id, topic, total, correct, quiz_title="Seed Quiz"):
    """Insert a quiz + attempt + responses directly (no LLM required)."""
    quiz_id = repo.create_quiz(workspace_id, quiz_title, "medium")
    topic_id = repo.get_or_create_topic(workspace_id, topic)
    question_ids = [
        repo.add_question(
            quiz_id, topic_id, "mcq", f"Question {i}",
            ["a", "b", "c", "d"], "0", None, "", [], 1.0,
        )
        for i in range(total)
    ]
    attempt_id = repo.create_attempt(workspace_id, quiz_id, float(total), float(correct))
    for index, question_id in enumerate(question_ids):
        is_correct = index < correct
        repo.add_response(
            attempt_id, question_id, "0" if is_correct else "1",
            is_correct, 1.0 if is_correct else 0.0, "seeded",
        )
    return attempt_id


def test_classification_bands_match_prd():
    service = ProgressService()
    assert service.classify(100.0) == "Strong"
    assert service.classify(85.0) == "Strong"
    assert service.classify(84.9) == "Good"
    assert service.classify(70.0) == "Good"
    assert service.classify(69.9) == "Needs improvement"
    assert service.classify(50.0) == "Needs improvement"
    assert service.classify(49.9) == "Weak"
    assert service.classify(0.0) == "Weak"
    assert service.classify(None) == "Not assessed"


def test_weak_topic_is_identified_and_recommended(workspace):
    _seed_attempt(workspace["workspace_id"], "Databases", total=10, correct=4)
    report = ProgressService().calculate_progress(workspace["workspace_id"])

    topic = next(t for t in report.topics if t.topic_name == "Databases")
    assert topic.answered == 10
    assert topic.accuracy == 40.0
    assert topic.classification == "Weak"
    assert topic.needs_practice is True
    assert topic.limited_evidence is False  # 10 >= 3 answered

    assert [t.topic_name for t in report.weak_topics] == ["Databases"]
    assert any("Databases" in message for message in report.recommendations)


def test_strong_topic_is_not_flagged(workspace):
    _seed_attempt(workspace["workspace_id"], "Networking", total=10, correct=9)
    report = ProgressService().calculate_progress(workspace["workspace_id"])

    topic = report.topics[0]
    assert topic.accuracy == 90.0
    assert topic.classification == "Strong"
    assert report.weak_topics == []
    assert any("Strong areas" in message for message in report.recommendations)


def test_limited_evidence_flag_for_few_answers(workspace):
    _seed_attempt(workspace["workspace_id"], "Optics", total=2, correct=0)
    report = ProgressService().calculate_progress(workspace["workspace_id"])

    topic = report.topics[0]
    assert topic.answered == 2
    assert topic.limited_evidence is True
    assert topic.needs_practice is True
    assert any("Limited evidence" in message for message in report.recommendations)


def test_overall_and_average_scores(workspace):
    _seed_attempt(workspace["workspace_id"], "Algebra", total=20, correct=17, quiz_title="A")
    _seed_attempt(workspace["workspace_id"], "Geometry", total=10, correct=5, quiz_title="B")
    report = ProgressService().calculate_progress(workspace["workspace_id"])

    assert report.attempts == 2
    assert report.questions_answered == 30
    assert report.overall_accuracy == 73.3  # 22 / 30
    assert report.average_attempt_percent == 67.5  # (85 + 50) / 2


def test_history_lists_attempts_with_percent(workspace):
    attempt_id = _seed_attempt(workspace["workspace_id"], "History", total=4, correct=3)
    report = ProgressService().calculate_progress(workspace["workspace_id"])

    assert len(report.history) == 1
    assert report.history[0]["attempt_id"] == attempt_id
    assert report.history[0]["percent"] == 75.0
    assert report.history[0]["quiz_title"] == "Seed Quiz"


def test_no_attempts_gives_starting_recommendation(workspace):
    report = ProgressService().calculate_progress(workspace["workspace_id"])
    assert report.attempts == 0
    assert report.topics == []
    assert any("No quizzes attempted" in message for message in report.recommendations)


def test_topic_stats_come_from_responses_not_attempt_totals(workspace):
    """PRD section 7: calculate statistics from stored responses."""
    attempt_id = _seed_attempt(workspace["workspace_id"], "Physics", total=10, correct=8)
    # Corrupt the denormalised attempt totals - statistics must not rely on them.
    with transaction() as conn:
        conn.execute(
            "UPDATE quiz_attempts SET total_marks = 999, obtained_marks = 0 "
            "WHERE attempt_id = ?",
            (attempt_id,),
        )

    report = ProgressService().calculate_progress(workspace["workspace_id"])
    topic = report.topics[0]
    assert topic.answered == 10
    assert topic.total_max == 10.0
    assert topic.obtained == 8.0
    assert topic.accuracy == 80.0  # from responses, not the corrupted totals


def test_progress_survives_restart(workspace, app_settings):
    """TC-20: results must survive an application restart."""
    from database import db_connection as db_conn

    _seed_attempt(workspace["workspace_id"], "Chemistry", total=5, correct=4)

    db_conn.set_database_path(None)  # simulate process exit
    db_conn.set_database_path(app_settings.sqlite_db_path)

    report = ProgressService().calculate_progress(workspace["workspace_id"])
    assert report.attempts == 1
    assert report.topics[0].accuracy == 80.0
