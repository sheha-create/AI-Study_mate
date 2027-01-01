"""Shared Streamlit helpers: navigation, topbar, workspace, styling, errors.

Every page script calls :func:`page_header` (which renders the brand/status
topbar and injects CSS). Navigation is declared once via ``st.navigation`` as
a top tab bar, so all eight modules live on one screen — never in a sidebar.

The visual layer follows the design system in ``assets/styles.css``: one
palette (deep navy ground, violet action, gradient cards — identical on
every page), Plus Jakarta Sans type, one button pair, one card style and
one citation tag.
"""
from __future__ import annotations

import html as html_lib
from pathlib import Path

import streamlit as st

from config import PROJECT_ROOT, get_settings
from database import repository as repo
from database.db_connection import init_db
from utils import constants
from utils.error_handler import friendly_error
from utils.logger import get_logger

logger = get_logger("ui")

_ASSETS_DIR = PROJECT_ROOT / "assets"
_STYLES_PATH = _ASSETS_DIR / "styles.css"

# --------------------------------------------------------------------------
# Icons (single-stroke, 24x24 grid, inherit currentColor)
# --------------------------------------------------------------------------
_ICON_PATHS: dict[str, str] = {
    "file": '<path d="M14 3v4a1 1 0 0 0 1 1h4"/><path d="M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v13a2 2 0 0 1-2 2z"/>',
    "upload": '<path d="M12 16V4"/><path d="M7 9l5-5 5 5"/><path d="M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "bulb": '<path d="M9 18h6"/><path d="M10 22h4"/><path d="M15.09 14c.18-.98.65-1.74 1.41-2.5A4.65 4.65 0 0 0 18 8 6 6 0 0 0 6 8c0 1 .23 2.23 1.5 3.5.76.76 1.23 1.52 1.41 2.5"/>',
    "book": '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
    "flask": '<path d="M8.5 2h7"/><path d="M10 2v7.5L4.6 19a2 2 0 0 0 1.7 3h11.4a2 2 0 0 0 1.7-3L14 9.5V2"/><path d="M6.8 16h10.4"/>',
    "cards": '<rect x="3" y="7" width="13" height="13" rx="2"/><path d="M7 4h11a2 2 0 0 1 2 2v11"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M7 14l4-4 3 3 5-6"/>',
    "check": '<path d="M4 12.5l5 5 11-11"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/>',
    "inbox": '<path d="M3 13h5l2 3h4l2-3h5"/><path d="M4.5 5h15l1.5 8v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5z"/>',
}


def icon_svg(name: str, size: int = 18) -> str:
    """Return an inline SVG for one of the shared line icons."""
    paths = _ICON_PATHS.get(name, _ICON_PATHS["file"])
    return (
        f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" '
        f'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true" focusable="false">{paths}</svg>'
    )


# --------------------------------------------------------------------------
# Navigation
# --------------------------------------------------------------------------
def _page(relative_path: str, title: str, icon: str, default: bool = False) -> "st.Page":
    return st.Page(str(PROJECT_ROOT / relative_path), title=title, icon=icon, default=default)


def run_navigation() -> None:
    """Declare the app navigation as a single-screen top tab bar.

    All eight modules live behind one window: the tab strip sits at the top
    of the content area (never in the sidebar), so switching modules never
    leaves the screen. CSS is injected here so it applies before any page
    renders.
    """
    _inject_css()
    navigation = {
        "": [
            _page("pages/1_Home.py", "Home", "🏠", default=True),
            _page("pages/2_My_Documents.py", "My Documents", "📄"),
            _page("pages/3_Ask_AI.py", "Ask AI", "💬"),
            _page("pages/4_Understand_Concepts.py", "Understand Concepts", "💡"),
            _page("pages/5_Summaries_Revision.py", "Summaries & Revision", "📝"),
            _page("pages/6_Quiz_Zone.py", "Quiz Zone", "🧪"),
            _page("pages/7_Flashcards.py", "Flashcards", "🃏"),
            _page("pages/8_My_Progress.py", "My Progress", "📈"),
        ],
    }
    st.navigation(navigation, position="top").run()


# --------------------------------------------------------------------------
# Workspace bootstrap (single default workspace, scoped queries everywhere)
# --------------------------------------------------------------------------
@st.cache_resource
def _bootstrap_database() -> str:
    """Create the schema and default workspace once per process."""
    init_db()
    return repo.get_or_create_default_workspace()["workspace_id"]


def get_workspace_id() -> str:
    if "workspace_id" not in st.session_state:
        st.session_state.workspace_id = _bootstrap_database()
    return st.session_state.workspace_id


def get_workspace() -> dict:
    workspace_id = get_workspace_id()
    return repo.get_workspace(workspace_id) or {
        "workspace_id": workspace_id,
        "name": "My Study Workspace",
    }


# --------------------------------------------------------------------------
# Topbar (brand + live status) and styling
# --------------------------------------------------------------------------
_LOGO_MARK = (
    '<svg viewBox="0 0 128 128" width="26" height="26" aria-hidden="true" focusable="false">'
    '<defs><linearGradient id="sm-logo-g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#9a8cff"/><stop offset="1" stop-color="#5b8cff"/>'
    "</linearGradient></defs>"
    '<rect x="8" y="8" width="112" height="112" rx="24" fill="url(#sm-logo-g)"/>'
    '<path d="M24 52 L64 32 L104 52 L64 72 Z" fill="#ffffff"/>'
    '<path d="M42 62 v16 c0 7 10 12 22 12 s22 -5 22 -12 V62 L64 74 Z" fill="#ffffff" opacity="0.72"/>'
    '<path d="M100 56 v18" stroke="#ffffff" stroke-width="4" stroke-linecap="round" fill="none"/>'
    '<circle cx="100" cy="79" r="4.5" fill="#ffffff"/></svg>'
)


def _inject_css() -> None:
    try:
        css = _STYLES_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    except OSError:  # pragma: no cover - styling is optional
        logger.warning("styles.css not found at %s", _STYLES_PATH)


def render_topbar() -> None:
    """Render the brand + status row at the top of the one screen.

    Replaces the old sidebar block: logo and app name on the left, live
    status pills (AI on/off, library index state, version) on the right.
    """
    workspace = get_workspace()
    settings = get_settings()

    indexed = repo.list_documents(
        workspace["workspace_id"], status=constants.DOC_STATUS_INDEXED
    )
    total_docs = len(repo.list_documents(workspace["workspace_id"]))

    if settings.has_llm_key:
        ai_pill = '<span class="sm-pill sm-pill--ok">AI on</span>'
    else:
        ai_pill = '<span class="sm-pill sm-pill--bad">AI off</span>'

    st.markdown(
        '<div class="sm-topbar">'
        f'<div class="sm-brand">{_LOGO_MARK}'
        f'<span class="sm-brand-name">{constants.APP_NAME}</span></div>'
        '<div class="sm-topbar-status">'
        f"{ai_pill}"
        f'<span class="sm-pill sm-pill--wait">{len(indexed)}/{total_docs} indexed</span>'
        f'<span class="sm-pill">v{constants.APP_VERSION}</span>'
        "</div></div>",
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------
# Page helpers
# --------------------------------------------------------------------------
def page_header(title: str, subtitle: str | None = None, eyebrow: str | None = None) -> None:
    """Render the shared header: topbar, eyebrow, heading, one line, hairline."""
    render_topbar()
    eyebrow_html = f'<div class="sm-eyebrow">{html_lib.escape(eyebrow)}</div>' if eyebrow else ""
    subtitle_html = f'<p class="sm-sub">{html_lib.escape(subtitle)}</p>' if subtitle else ""
    st.markdown(
        f'<header class="sm-head">{eyebrow_html}<h1>{html_lib.escape(title)}</h1>'
        f"{subtitle_html}</header><div class=\"sm-rule\"></div>",
        unsafe_allow_html=True,
    )


def empty_state(title: str, body: str, icon: str = "inbox") -> None:
    """Render the shared empty state: icon, title, one explanatory line."""
    st.markdown(
        f'<div class="sm-empty"><div class="sm-empty-icon">{icon_svg(icon)}</div>'
        f"<h4>{html_lib.escape(title)}</h4><p>{html_lib.escape(body)}</p></div>",
        unsafe_allow_html=True,
    )


def show_error(exc: BaseException) -> None:
    """Display any exception with a safe, student-friendly message."""
    logger.warning("UI error: %s", type(exc).__name__)
    st.error(friendly_error(exc))


def get_indexed_documents(workspace_id: str) -> list[dict]:
    return repo.list_documents(workspace_id, status=constants.DOC_STATUS_INDEXED)


def document_scope_selector(workspace_id: str) -> list[str] | None:
    """Optional multi-select limiting retrieval to chosen documents.

    Returns ``None`` when nothing is selected (= search all documents).
    """
    documents = get_indexed_documents(workspace_id)
    if len(documents) < 2:
        return None
    labels = {f"{d['file_name']} ({d['total_pages']}p)": d["document_id"] for d in documents}
    chosen = st.multiselect(
        "Search scope (optional)",
        options=list(labels.keys()),
        help="Limit answers to specific documents. Leave empty to search all documents.",
    )
    if not chosen:
        return None
    return [labels[c] for c in chosen]


def resolve_citations(
    source_ids: list[str],
    workspace_id: str,
    topic: str = "",
    document_ids: list[str] | None = None,
) -> list:
    """Resolve chunk IDs from stored quiz/flashcard/explanation metadata."""
    if not source_ids:
        return []
    import re
    from services.citation_validator import ResolvedSource  # noqa: PLC0415

    unique_ids = list(dict.fromkeys(sid for sid in source_ids if sid))
    by_id: dict[str, dict] = {}
    try:
        from services.vector_store import get_vector_store  # local import: avoids cycles

        rows = get_vector_store().get_by_ids(unique_ids, workspace_id)
        by_id = {row["chunk_id"]: row for row in rows}
    except Exception:  # pragma: no cover - citations are best effort in the UI
        logger.warning("Could not resolve citation ids from vector store", exc_info=True)

    resolved: list[ResolvedSource] = []
    for sid in unique_ids:
        row = by_id.get(sid)
        if row is not None and row.get("file_name"):
            resolved.append(
                ResolvedSource(
                    chunk_id=sid,
                    file_name=row["file_name"],
                    page_number=int(row.get("page_number") or 1),
                )
            )
            continue
        # Fallback for deleted documents: preserve page reference from chunk_id
        # (e.g. doc001_page12_chunk03) so historical citations remain visible.
        match = re.search(r"_page(\d+)_chunk", sid)
        page_num = int(match.group(1)) if match else 1
        resolved.append(
            ResolvedSource(
                chunk_id=sid,
                file_name="Deleted document",
                page_number=page_num,
            )
        )
    return resolved


def render_citations(sources, documents: list[dict] | None = None) -> None:
    """Show resolved citations as chips; badge deleted sources (FR-05)."""
    if not sources:
        return
    known_names = {d["file_name"] for d in documents} if documents is not None else set()
    chips: list[str] = []
    for source in sources:
        file_name = html_lib.escape(str(source.file_name))
        gone = source.file_name == "Deleted document" or (
            documents is not None and source.file_name not in known_names
        )
        if gone:
            file_name += f" ({html_lib.escape(constants.SOURCE_DELETED_LABEL)})"
        cls = "sm-cite is-gone" if gone else "sm-cite"
        chips.append(
            f'<span class="{cls}">{icon_svg("file")}{file_name} '
            f"<b>p.{source.page_number}</b></span>"
        )
    st.markdown(
        f'<div class="sm-cites"><span class="sm-cites-label">Sources</span>'
        f'{"".join(chips)}</div>',
        unsafe_allow_html=True,
    )


def render_fallback(message: str | None = None) -> None:
    st.info(message or constants.FALLBACK_RESPONSE)


def topic_selector(workspace_id: str, label: str = "Topic") -> str:
    """Pick a known topic or type a custom one; returns the topic string."""
    known = [t["topic_name"] for t in repo.list_topics(workspace_id)]
    custom_label = "(enter a custom topic)"
    options = known + [custom_label] if known else [custom_label]
    choice = st.selectbox(label, options, index=len(options) - 1)
    if choice == custom_label:
        return st.text_input("Custom topic", placeholder="e.g. Database transactions")
    return choice
