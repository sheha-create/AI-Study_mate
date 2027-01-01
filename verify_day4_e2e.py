"""Day-4 end-to-end verification: RAG Q&A, summary, quiz + score, progress (SQLite)."""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from config import get_settings
from database import repository as repo
from services.quiz_service import get_quiz_service
from services.rag_service import get_rag_service
from services.summary_service import get_summary_service
from services.progress_service import get_progress_service
from utils import constants


def main() -> int:
    settings = get_settings()
    print(f"llm key loaded : {settings.has_llm_key}")
    workspace_id = repo.get_or_create_default_workspace()["workspace_id"]
    docs = repo.list_documents(workspace_id)
    print(f"indexed docs   : {len(docs)} -> {[d['file_name'] for d in docs]}")
    if not docs:
        print("FAIL: no indexed document")
        return 1

    try:
        # 1) RAG Q&A - supported question with page citations
        rag = get_rag_service()
        result = rag.answer_question(
            "What are the main topics covered in these notes?",
            workspace_id,
            document_ids=[d["document_id"] for d in docs],
        )
        print(f"\n[1] Q&A status : {result.status}")
        print(f"    answer      : {result.answer[:140]}...")
        print(
            "    sources     : "
            + ", ".join(f"{s.file_name} p.{s.page_number} ({s.chunk_id})" for s in result.sources)
        )
        assert result.status == constants.STATUS_SUPPORTED, "expected supported answer"
        assert result.sources, "expected page-number citations"

        # 2) FR-06 abstention
        abstain = rag.answer_question(
            "What is the capital of Mars and the recipe for apple pie?",
            workspace_id,
            document_ids=[d["document_id"] for d in docs],
        )
        print(f"\n[2] abstain    : {abstain.status}")
        print(f"    message     : {abstain.answer[:120]}...")
        assert abstain.status == constants.STATUS_INSUFFICIENT_CONTEXT, "expected abstention"
        assert "do not contain sufficient information" in abstain.answer, "PRD sentence missing"

        # 3) Summary
        summary = get_summary_service().summarize(
            "main topics and requirements", workspace_id, [d["document_id"] for d in docs]
        )
        print(f"\n[3] summary    : overview {len(summary.overview)} chars, "
              f"{len(summary.revision_points)} revision points, "
              f"{len(summary.key_concepts)} concepts")
        assert summary.overview.strip(), "empty summary"

        # 4) Quiz generate + submit + score, saved to SQLite
        quiz = get_quiz_service().generate_quiz(
            workspace_id, "main topics and requirements", 3, constants.QUESTION_TYPE_MCQ, "medium",
            document_ids=[d["document_id"] for d in docs],
        )
        answers = {}
        for q in quiz.questions:
            if q["question_type"] == constants.QUESTION_TYPE_MCQ and q.get("options"):
                answers[q["question_id"]] = "0"  # pick option A
            else:
                answers[q["question_id"]] = "test answer"
        graded = get_quiz_service().evaluate_quiz(workspace_id, quiz.quiz_id, answers)
        print(f"\n[4] quiz       : {len(quiz.questions)} MCQs graded -> "
              f"{graded.obtained_marks:g}/{graded.total_marks:g} ({graded.percent:g}%)")
        assert graded.attempt_id, "attempt not persisted"

        # 5) Progress from SQLite
        report = get_progress_service().calculate_progress(workspace_id)
        print(f"\n[5] progress   : attempts={report.attempts}, "
              f"answered={report.questions_answered}, "
              f"avg={report.average_attempt_percent}%, "
              f"weak topics={[t.topic_name for t in report.weak_topics]}")
        assert report.attempts >= 1, "attempt missing from SQLite"
        assert report.history, "history empty"

        print("\nRESULT: OK - RAG, abstention, summary, quiz score and SQLite progress all verified")
        return 0
    except Exception:
        traceback.print_exc()
        print("\nRESULT: FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
