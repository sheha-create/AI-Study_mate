"""My Progress - scores, weak topics and recommendations (FR-05)."""
import pandas as pd
import plotly.express as px
import streamlit as st

from services.progress_service import get_progress_service
from utils import constants
from utils.ui_helpers import empty_state, get_workspace_id, page_header

page_header(
    "My Progress",
    "Attempt history, topic accuracy, weak topics and practice recommendations.",
    eyebrow="Practice · Module 07",
)

workspace_id = get_workspace_id()
report = get_progress_service().calculate_progress(workspace_id)

if report.attempts == 0:
    empty_state(
        "No quiz attempts yet",
        "Take a quiz and your scores, topic accuracy and weak topics will appear "
        "here.",
        icon="chart",
    )
    for message in report.recommendations:
        st.caption(message)
    st.page_link(
        "pages/6_Quiz_Zone.py", label="Go to Quiz Zone", use_container_width=True
    )
    st.stop()

# --------------------------------------------------------------------------
# Headline metrics
# --------------------------------------------------------------------------
row1 = st.columns(4)
row1[0].metric("Quizzes attempted", report.attempts)
row1[1].metric("Questions answered", report.questions_answered)
row1[2].metric(
    "Overall accuracy",
    f"{report.overall_accuracy:g}%" if report.overall_accuracy is not None else constants.BAND_NOT_ASSESSED,
)
row1[3].metric(
    "Average quiz score",
    f"{report.average_attempt_percent:g}%" if report.average_attempt_percent is not None else "—",
)

st.write("")

# --------------------------------------------------------------------------
# Topic accuracy
# --------------------------------------------------------------------------
st.subheader("Accuracy by topic")

if not report.topics:
    st.caption("No recorded responses yet.")
else:
    table = pd.DataFrame(
        [
            {
                "Topic": t.topic_name,
                "Answered": t.answered,
                "Accuracy %": t.accuracy if t.accuracy is not None else None,
                "Classification": t.classification,
                "Evidence": (
                    constants.LIMITED_EVIDENCE_LABEL.format(
                        n=constants.LIMITED_EVIDENCE_MIN_ANSWERS
                    )
                    if t.limited_evidence
                    else "Sufficient"
                ),
            }
            for t in report.topics
        ]
    )
    st.dataframe(table, use_container_width=True, hide_index=True)

    chart_rows = [t for t in report.topics if t.accuracy is not None]
    if chart_rows:
        frame = pd.DataFrame(
            {"Topic": [t.topic_name for t in chart_rows], "Accuracy": [t.accuracy for t in chart_rows]}
        )
        fig = px.bar(
            frame,
            x="Topic",
            y="Accuracy",
            text=frame["Accuracy"].round(0).astype(str) + "%",
            color=frame["Accuracy"].apply(
                lambda value: "Strong" if value >= 85 else "Good" if value >= 70 else "Needs practice"
            ),
            color_discrete_map={
                "Strong": "#6fd69b",
                "Good": "#5b8cff",
                "Needs practice": "#ff9b92",
            },
            labels={"Accuracy": "Accuracy (%)", "color": "Band"},
        )
        fig.add_hline(
            y=constants.PRACTICE_THRESHOLD,
            line_dash="dash",
            line_color="#23263f",
            annotation_text=f"Practice threshold {constants.PRACTICE_THRESHOLD:g}%",
            annotation_font_size=11,
            annotation_font_color="#a4a8c4",
        )
        fig.update_layout(
            height=400,
            yaxis_range=[0, 112],
            showlegend=False,
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            font=dict(
                family="Plus Jakarta Sans, system-ui, sans-serif",
                size=13,
                color="#f2f3fb",
            ),
            margin=dict(l=8, r=8, t=44, b=8),
            yaxis=dict(gridcolor="#23263f", zeroline=False, ticksuffix="%", title=""),
            xaxis=dict(tickfont=dict(size=12), title=""),
        )
        fig.update_traces(
            textposition="outside",
            textfont_size=13,
            marker_line_width=1,
            marker_line_color="rgba(242, 243, 251, 0.25)",
            cliponaxis=False,
        )
        st.plotly_chart(fig, use_container_width=True)

# --------------------------------------------------------------------------
# Weak topics and recommendations
# --------------------------------------------------------------------------
left, right = st.columns(2)

with left:
    st.subheader("Weak topics")
    if not report.weak_topics:
        st.success("No topic is below the practice threshold.")
    else:
        for topic in report.weak_topics:
            note = (
                f" · {constants.LIMITED_EVIDENCE_LABEL.format(n=3)}"
                if topic.limited_evidence
                else ""
            )
            st.warning(
                f"**{topic.topic_name}** — {topic.accuracy:g}% "
                f"({topic.classification}){note}"
            )

with right:
    st.subheader("Recommendations")
    for message in report.recommendations:
        st.markdown(f"- {message}")

# --------------------------------------------------------------------------
# History
# --------------------------------------------------------------------------
st.subheader("Attempt history")
history_rows = [
    {
        "Completed": attempt["completed_at"],
        "Quiz": attempt["quiz_title"],
        "Difficulty": attempt["difficulty"],
        "Score": f"{attempt['obtained_marks']:g}/{attempt['total_marks']:g}",
        "Result %": attempt["percent"],
    }
    for attempt in report.history
]
st.dataframe(history_rows, use_container_width=True, hide_index=True)

st.caption(
    "Statistics are calculated from stored responses. "
    "Fewer than three answered questions per topic is reported as limited evidence."
)
