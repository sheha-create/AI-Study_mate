"""My Documents - upload, process, list and delete PDFs (FR-01)."""
import html
from pathlib import Path

import streamlit as st

from config import get_settings
from database import repository as repo
from services.ingestion_service import ingest_upload
from services.vector_store import get_vector_store
from utils import constants
from utils.error_handler import StudyMateError, ValidationError
from utils.ui_helpers import empty_state, get_workspace_id, icon_svg, page_header

page_header(
    "My Documents",
    "Upload PDFs - they are validated, extracted per page, chunked, embedded and indexed.",
    eyebrow="Study · Module 01",
)

settings = get_settings()
workspace_id = get_workspace_id()

for kind, message in st.session_state.pop("doc_feedback", []):
    if kind == "success":
        st.success(message)
    elif kind == "warning":
        st.warning(message)
    else:
        st.error(message)

# --------------------------------------------------------------------------
# Upload
# --------------------------------------------------------------------------
uploaded_files = st.file_uploader(
    "Choose one or more PDF files",
    type=["pdf"],
    accept_multiple_files=True,
    help=f"Text-based PDFs only · up to {settings.max_file_size_mb} MB each · OCR is not supported in the MVP",
)

if uploaded_files and st.button("Process uploads", type="primary"):
    feedback: list[tuple[str, str]] = []
    for uploaded in uploaded_files:
        data = uploaded.getvalue()
        bar = st.progress(0.0, text=f"Starting {uploaded.name}…")
        try:
            record = ingest_upload(
                workspace_id=workspace_id,
                file_name=uploaded.name,
                data=data,
                progress=lambda phase, fraction, _name=uploaded.name: bar.progress(
                    fraction, text=f"{_name}: {phase}"
                ),
            )
            bar.progress(1.0, text=f"{record.file_name}: done")
            feedback.append(
                (
                    "success",
                    f"**{record.file_name}** indexed — {record.total_pages} page(s), "
                    "ready for questions.",
                )
            )
        except ValidationError as exc:
            bar.progress(1.0, text="Stopped")
            if exc.user_message == constants.ERROR_MESSAGES["duplicate"]:
                feedback.append(("warning", f"**{uploaded.name}**: {exc.user_message}"))
            else:
                feedback.append(("error", f"**{uploaded.name}**: {exc.user_message}"))
        except StudyMateError as exc:
            bar.progress(1.0, text="Failed")
            feedback.append(("error", f"**{uploaded.name}**: {exc.user_message}"))
        except Exception:  # pragma: no cover - safety net
            bar.progress(1.0, text="Failed")
            feedback.append(("error", f"**{uploaded.name}**: {constants.ERROR_MESSAGES['db_failure']}"))
    st.session_state["doc_feedback"] = feedback
    st.rerun()

st.write("")

# --------------------------------------------------------------------------
# Document list
# --------------------------------------------------------------------------
documents = repo.list_documents(workspace_id)
if not documents:
    empty_state(
        "No documents in this library yet",
        "Upload a text-based PDF above. Once it is indexed you can ask questions, "
        "generate explanations, summaries, quizzes and flashcards from it.",
        icon="upload",
    )
    st.stop()

st.markdown(
    f'<div class="sm-section"><h2>Your library ({len(documents)})</h2></div>',
    unsafe_allow_html=True,
)

store = get_vector_store()
uploads_dir = settings.uploads_dir

for document in documents:
    with st.container(border=True):
        left, middle, right = st.columns([5, 3.4, 1])

        if document["status"] == constants.DOC_STATUS_INDEXED:
            pill = '<span class="sm-pill sm-pill--ok">Indexed</span>'
        elif document["status"] == constants.DOC_STATUS_PROCESSING:
            pill = '<span class="sm-pill sm-pill--wait">Processing</span>'
        else:
            pill = '<span class="sm-pill sm-pill--bad">Failed</span>'

        with left:
            st.markdown(
                f'<div class="sm-card-head">{icon_svg("file")}'
                f"<h4>{html.escape(str(document['file_name']))}</h4></div>",
                unsafe_allow_html=True,
            )
        with middle:
            chunk_count = (
                store.count_document(document["document_id"], workspace_id)
                if document["status"] == constants.DOC_STATUS_INDEXED
                else 0
            )
            st.markdown(pill, unsafe_allow_html=True)
            st.caption(
                f"{document['total_pages']} page(s) · {chunk_count} passage(s) · "
                f"uploaded {document['uploaded_at']}"
            )
        with right:
            if st.button("Delete", key=f"del_{document['document_id']}", use_container_width=True):
                try:
                    store.delete_document(document["document_id"], workspace_id)
                    repo.delete_document(document["document_id"], workspace_id)
                    for leftover in uploads_dir.glob(f"{document['document_id']}_*"):
                        try:
                            leftover.unlink()
                        except OSError:
                            pass
                    st.session_state["doc_feedback"] = [
                        ("success", f"Deleted **{document['file_name']}**.")
                    ]
                    st.rerun()
                except StudyMateError as exc:
                    st.error(exc.user_message)

        if document["status"] == constants.DOC_STATUS_FAILED:
            st.caption(
                "This upload failed - typically an unreadable, encrypted or scanned "
                "PDF. Fix the file and upload it again."
            )

st.divider()
st.caption(
    "Deleting a document removes its file, metadata and search vectors. "
    "Existing quiz results and flashcards keep their stored citations, marked as "
    "'source file deleted'."
)
