"""Progress analytics (FR-05, PRD section 7).

All statistics are calculated from stored quiz responses - never from
redundant totals - and survive application restarts via SQLite.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from config import Settings, get_settings
from database import repository as repo
from utils import constants
from utils.logger import get_logger
from utils.validators import validate_workspace_id

logger = get_logger("progress_service")


@dataclass
class TopicStat:
    topic_name: str
    answered: int
    obtained: float
    total_max: float
    accuracy: float | None  # None => not assessed (zero attempted marks)
    classification: str
    limited_evidence: bool
    needs_practice: bool


@dataclass
class ProgressReport:
    attempts: int = 0
    questions_answered: int = 0
    questions_full_credit: int = 0
    overall_accuracy: float | None = None
    average_attempt_percent: float | None = None
    topics: list[TopicStat] = field(default_factory=list)
    weak_topics: list[TopicStat] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)


class ProgressService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    # -- classification ------------------------------------------------
    def classify(self, accuracy: float | None) -> str:
        """Map an accuracy percentage to the PRD classification bands."""
        if accuracy is None:
            return constants.BAND_NOT_ASSESSED
        for lower_bound, label in constants.ACCURACY_BANDS:
            if accuracy >= lower_bound:
                return label
        return "Weak"  # pragma: no cover - bands start at 0

    # -- calculation ---------------------------------------------------
    def calculate_progress(self, workspace_id: str) -> ProgressReport:
        validate_workspace_id(workspace_id)
        overall = repo.overall_stats(workspace_id)
        attempts = repo.list_attempts(workspace_id)

        history = []
        attempt_percents: list[float] = []
        for attempt in attempts:
            total = float(attempt["total_marks"])
            obtained = float(attempt["obtained_marks"])
            percent = round(obtained / total * 100, 1) if total else 0.0
            attempt_percents.append(percent)
            history.append({**attempt, "percent": percent})

        total_max = float(overall.get("total_max") or 0)
        obtained_total = float(overall.get("obtained") or 0)
        overall_accuracy = round(obtained_total / total_max * 100, 1) if total_max > 0 else None
        average_attempt = (
            round(sum(attempt_percents) / len(attempt_percents), 1)
            if attempt_percents
            else None
        )

        topics = self._topic_stats(workspace_id)
        weak = [t for t in topics if t.needs_practice]
        weak.sort(key=lambda t: (t.accuracy if t.accuracy is not None else -1))

        report = ProgressReport(
            attempts=int(overall.get("attempts") or 0),
            questions_answered=int(overall.get("answered_answered") or 0),
            questions_full_credit=int(overall.get("answered_full_credit") or 0),
            overall_accuracy=overall_accuracy,
            average_attempt_percent=average_attempt,
            topics=topics,
            weak_topics=weak,
            history=history,
        )
        report.recommendations = self._recommendations(report)
        return report

    def _topic_stats(self, workspace_id: str) -> list[TopicStat]:
        rows = repo.topic_stats(workspace_id)
        min_answers = self.settings.limited_evidence_min_answers
        threshold = self.settings.practice_threshold
        stats: list[TopicStat] = []
        for row in rows:
            total_max = float(row["total_max"] or 0)
            obtained = float(row["obtained"] or 0)
            answered = int(row["answered"] or 0)
            accuracy = round(obtained / total_max * 100, 1) if total_max > 0 else None
            limited = answered < min_answers
            needs_practice = accuracy is not None and accuracy < threshold
            stats.append(
                TopicStat(
                    topic_name=row["topic_name"],
                    answered=answered,
                    obtained=round(obtained, 2),
                    total_max=round(total_max, 2),
                    accuracy=accuracy,
                    classification=self.classify(accuracy),
                    limited_evidence=limited,
                    needs_practice=needs_practice,
                )
            )
        return stats

    # -- recommendations ------------------------------------------------
    def _recommendations(self, report: ProgressReport) -> list[str]:
        min_answers = self.settings.limited_evidence_min_answers
        messages: list[str] = []

        if report.attempts == 0:
            messages.append(
                "No quizzes attempted yet - take a quiz in Quiz Zone to start tracking "
                "your progress."
            )
            return messages

        for topic in report.weak_topics:
            if topic.limited_evidence:
                messages.append(
                    f"Limited evidence for '{topic.topic_name}': answer at least "
                    f"{min_answers - topic.answered} more question(s) before drawing "
                    "conclusions."
                )
            else:
                messages.append(
                    f"Practise '{topic.topic_name}' next - accuracy "
                    f"{topic.accuracy}% ({topic.classification})."
                )

        strong = [t for t in report.topics if t.classification == "Strong"]
        if strong:
            names = ", ".join(t.topic_name for t in strong[:3])
            messages.append(f"Strong areas: {names}. Keep them sharp with quick revisions.")

        if not report.weak_topics:
            messages.append(
                "No topic is below the practice threshold - try a harder difficulty "
                "or a new topic."
            )
        return messages


def get_progress_service() -> ProgressService:
    return ProgressService()
