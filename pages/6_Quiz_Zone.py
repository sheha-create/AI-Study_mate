"""Quiz Zone - generate, attempt and grade quizzes (FR-04, FR-05)."""
import streamlit as st

from database import repository as repo
from services.quiz_service import get_quiz_service
from utils import constants
from utils.error_handler import InsufficientEvidenceError, LLMError, StudyMateError, friendly_error
from utils.ui_helpers import (
    document_scope_selector,
    empty_state,
    get_indexed_documents,
    get_workspace_id,
    page_header,
    render_citations,
    resolve_citations,
    topic_selector,
)

page_header(
    "Quiz Zone",
    "MCQs and short answers generated from your documents, graded with feedback.",
    eyebrow="Practice · Module 05",
)

workspace_id = get_workspace_id()
documents = get_indexed_documents(workspace_id)

if not documents:
    empty_state(
        "Nothing indexed to quiz you on yet",
        "Upload and process a PDF on My Documents first - questions are generated "
        "from indexed material only.",
        icon="upload",
    )
    st.page_link("pages/2_My_Documents.py", label="Go to My Documents")
    st.stop()

service = get_quiz_service()
scope = document_scope_selector(workspace_id)

TYPE_LABELS = {
    "Mixed": "mixed",
    "Multiple choice (MCQ)": constants.QUESTION_TYPE_MCQ,
    "Short answer": constants.QUESTION_TYPE_SHORT,
}

# --------------------------------------------------------------------------
# Generator
# --------------------------------------------------------------------------
topic = topic_selector(workspace_id, "Quiz topic")
with st.form("quiz_config"):
    col1, col2, col3 = st.columns(3)
    count = col1.slider("Questions", 1, 20, 5)
    type_label = col2.selectbox("Question type", list(TYPE_LABELS.keys()))
    difficulty = col3.selectbox("Difficulty", list(constants.DIFFICULTIES), index=1)
    generate = st.form_submit_button("Generate quiz", type="primary", use_container_width=True)

if generate:
    try:
        with st.spinner("Researching your documents and writing questions…"):
            quiz = service.generate_quiz(
                workspace_id,
                topic,
                count,
                TYPE_LABELS[type_label],
                difficulty,
                document_ids=scope,
            )
        st.session_state.active_quiz = {
            "quiz_id": quiz.quiz_id,
            "title": quiz.title,
            "difficulty": quiz.difficulty,
            "questions": quiz.questions,
            "topic": topic,
        }
        st.session_state.quiz_result = None
    except InsufficientEvidenceError as exc:
        st.session_state.active_quiz = None
        st.info(exc.user_message)
    except (LLMError, StudyMateError) as exc:
        st.session_state.active_quiz = None
        st.error(friendly_error(exc))

# --------------------------------------------------------------------------
# Attempt
# --------------------------------------------------------------------------
active = st.session_state.get("active_quiz")
if active:
    st.divider()
    st.subheader(active["title"])
    st.caption(
        f"Difficulty: **{active['difficulty']}** · {len(active['questions'])} question(s) · "
        "results are saved to My Progress"
    )

    # Resolve citation chunk IDs once for the whole quiz.
    all_source_ids = sorted(
        {sid for q in active["questions"] for sid in (q.get("sources") or [])}
    )
    citation_map = {
        c.chunk_id: c for c in resolve_citations(all_source_ids, workspace_id, active["topic"], scope)
    }

    with st.form("quiz_form"):
        for question in active["questions"]:
            with st.container(border=True):
                type_name = (
                    "MCQ" if question["question_type"] == constants.QUESTION_TYPE_MCQ
                    else "Short answer"
                )
                st.markdown(f"**{question['question_text']}**")
                st.caption(
                    f"{type_name} · {question['max_marks']:g} mark(s) · "
                    f"topic: {question.get('topic_name') or active['topic']}"
                )
                if question["question_type"] == constants.QUESTION_TYPE_MCQ:
                    options = question.get("options") or []
                    letters = ["A", "B", "C", "D"]
                    st.radio(
                        "Choose one",
                        options=[f"{letters[i]}. {text}" for i, text in enumerate(options)],
                        key=f"ans_{question['question_id']}",
                        index=None,
                        label_visibility="collapsed",
                    )
                else:
                    st.text_area(
                        "Your answer",
                        key=f"ans_{question['question_id']}",
                        height=80,
                        label_visibility="collapsed",
                        placeholder="Type your answer…",
                    )
        submitted = st.form_submit_button("Submit answers", type="primary", use_container_width=True)

    if submitted:
        answers = {
            q["question_id"]: (st.session_state.get(f"ans_{q['question_id']}") or "")
            for q in active["questions"]
        }
        # Map radio labels back to option indices for MCQ grading.
        for question in active["questions"]:
            if question["question_type"] == constants.QUESTION_TYPE_MCQ:
                raw = answers[question["question_id"]]
                answers[question["question_id"]] = str(raw.split(".", 1)[0]) if raw else ""
        try:
            with st.spinner("Grading your answers…"):
                result = service.evaluate_quiz(workspace_id, active["quiz_id"], answers)
            st.session_state.quiz_result = {
                "attempt_id": result.attempt_id,
                "quiz_id": result.quiz_id,
                "total": result.total_marks,
                "obtained": result.obtained_marks,
                "percent": result.percent,
                "responses": [
                    {
                        "question_id": r.question_id,
                        "question_text": r.question_text,
                        "type": r.question_type,
                        "options": r.options,
                        "student_answer": r.student_answer,
                        "correct_display": r.correct_display,
                        "marks": r.marks_awarded,
                        "max_marks": r.max_marks,
                        "is_correct": r.is_correct,
                        "feedback": r.feedback,
                        "topic": r.topic_name,
                        "sources": r.sources,
                    }
                    for r in result.responses
                ],
            }
            st.session_state.active_quiz = None
            for key in list(st.session_state.keys()):
                if key.startswith("ans_"):
                    del st.session_state[key]
            st.rerun()
        except StudyMateError as exc:
            st.error(friendly_error(exc))

# --------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------
result = st.session_state.get("quiz_result")
if result:
    st.divider()
    st.subheader("Results")

    col1, col2, col3 = st.columns(3)
    col1.metric("Score", f"{result['obtained']:g} / {result['total']:g}")
    col2.metric("Percentage", f"{result['percent']:g}%")
    answered = len(result["responses"])
    full = sum(1 for r in result["responses"] if r["is_correct"])
    col3.metric("Fully correct", f"{full} / {answered}")

    st.progress(min(result["percent"] / 100.0, 1.0))

    for response in result["responses"]:
        mark = "✓" if response["is_correct"] else "✗"
        with st.expander(f"{mark} {response['question_text'][:90]}"):
            st.write(response["question_text"])
            if response["type"] == constants.QUESTION_TYPE_MCQ and response["options"]:
                letters = ["A", "B", "C", "D"]
                correct_letter = response["correct_display"][:1]
                try:
                    chosen_index = int(response["student_answer"]) if response["student_answer"] else None
                except ValueError:
                    chosen_index = None
                for index, option in enumerate(response["options"]):
                    suffix = ""
                    if letters[index] == correct_letter:
                        suffix = " ✓ correct answer"
                    if chosen_index == index:
                        suffix += " ← your choice"
                    st.markdown(f"- {letters[index]}. {option}{suffix}")
            else:
                st.markdown(f"**Your answer:** {response['student_answer'] or '(not answered)'}")
                st.markdown(f"**Expected:** {response['correct_display']}")
            st.caption(response["feedback"])
            if response["sources"]:
                resolved = resolve_citations(
                    response["sources"], workspace_id, response.get("topic") or "", scope
                )
                if resolved:
                    render_citations(resolved, documents)
            st.caption(f"Marks: {response['marks']:g} / {response['max_marks']:g}")

    st.page_link(
        "pages/8_My_Progress.py",
        label="See progress and weak topics",
        use_container_width=True,
    )
    if st.button("Take another quiz"):
        st.session_state.quiz_result = None
        st.rerun()

# --------------------------------------------------------------------------
# History
# --------------------------------------------------------------------------
attempts = repo.list_attempts(workspace_id)
if attempts:
    st.divider()
    st.subheader("Recent attempts")
    rows = []
    for attempt in attempts:
        total = float(attempt["total_marks"])
        percent = round(float(attempt["obtained_marks"]) / total * 100, 1) if total else 0.0
        rows.append(
            {
                "Completed": attempt["completed_at"],
                "Quiz": attempt["quiz_title"],
                "Difficulty": attempt["difficulty"],
                "Score": f"{attempt['obtained_marks']:g}/{total:g}",
                "Result %": percent,
            }
        )
    st.dataframe(rows, use_container_width=True, hide_index=True)
