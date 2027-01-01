"""Application-wide constants: names, messages, labels and analytics bands."""

APP_NAME = "AI StudyMate"
APP_TAGLINE = "Document Q&A + Learning Companion"
APP_VERSION = "1.0"
APP_ORG = "Study workspace"

# --- Page definitions (order matches the sidebar navigation) ---
PAGE_HOME = "Home"
PAGE_DOCUMENTS = "My Documents"
PAGE_QA = "Ask AI"
PAGE_CONCEPTS = "Understand Concepts"
PAGE_SUMMARIES = "Summaries & Revision"
PAGE_QUIZ = "Quiz Zone"
PAGE_FLASHCARDS = "Flashcards"
PAGE_PROGRESS = "My Progress"

# --- Document lifecycle ---
DOC_STATUS_PROCESSING = "processing"
DOC_STATUS_INDEXED = "indexed"
DOC_STATUS_FAILED = "failed"

# --- Q&A contract (see PRD section 6) ---
STATUS_SUPPORTED = "supported"
STATUS_INSUFFICIENT_CONTEXT = "insufficient_context"

# Exact fallback text mandated by the PRD.
FALLBACK_RESPONSE = (
    "The uploaded study materials do not contain sufficient information to answer this "
    "question. Please upload a relevant document or ask a question related to the "
    "available materials."
)

# --- Question types / difficulty ---
QUESTION_TYPE_MCQ = "mcq"
QUESTION_TYPE_SHORT = "short_answer"
QUESTION_TYPE_LABELS = {
    QUESTION_TYPE_MCQ: "Multiple choice (MCQ)",
    QUESTION_TYPE_SHORT: "Short answer",
}
DIFFICULTIES = ("easy", "medium", "hard")

# --- Quiz scoring ---
MCQ_DEFAULT_MARKS = 1
SHORT_ANSWER_DEFAULT_MARKS = 2

# --- Accuracy classification bands (PRD section 7) ---
# (lower bound inclusive, label)
ACCURACY_BANDS = (
    (85.0, "Strong"),
    (70.0, "Good"),
    (50.0, "Needs improvement"),
    (0.0, "Weak"),
)
BAND_NOT_ASSESSED = "Not assessed"
PRACTICE_THRESHOLD = 70.0  # recommend practice below 70 %
LIMITED_EVIDENCE_MIN_ANSWERS = 3  # fewer than three answered questions = limited evidence

# --- Error messages (user-facing, never contain secrets) ---
ERROR_MESSAGES = {
    "no_file": "Please upload a PDF file first.",
    "invalid_type": "Only PDF files are supported. Please upload a PDF document.",
    "too_large": "The file exceeds the {max_mb} MB limit. Please upload a smaller PDF.",
    "bad_header": "This file does not look like a valid PDF (missing %PDF header).",
    "corrupt": "This PDF could not be opened. The file may be corrupted - please re-export it and try again.",
    "encrypted": "This PDF is password protected. Please upload an unlocked copy.",
    "no_pages": "This PDF contains no pages.",
    "empty_text": (
        "No extractable text was found. This looks like a scanned PDF; "
        "OCR is not supported in the MVP."
    ),
    "duplicate": "This file is already in your library (duplicate detected by content hash).",
    "no_documents": "No documents yet. Upload a PDF on the My Documents page to get started.",
    "no_indexed_documents": "No indexed documents available. Please upload and process a PDF first.",
    "invalid_query": "Please enter a question (1-2000 characters).",
    "invalid_topic": "Please enter a topic name (1-120 characters).",
    "invalid_count": "Question/card count must be between {min} and {max}.",
    "invalid_type": "Unknown question type. Choose MCQ or short answer.",
    "invalid_difficulty": "Unknown difficulty. Choose easy, medium or hard.",
    "api_key_missing": (
        "The Gemini API key is not configured. Add GEMINI_API_KEY to your .env file "
        "to enable AI generation (see README.md)."
    ),
    "llm_failure": "The AI service is temporarily unavailable. Please try again in a moment.",
    "llm_invalid_output": "The AI returned an invalid response. Please try again.",
    "db_failure": "A storage error occurred. Your previous data is safe; please try again.",
    "unauthorized": "You do not have access to this workspace.",
    "delete_failed": "The document could not be deleted. Please try again.",
}

# --- Status / labels ---
LIMITED_EVIDENCE_LABEL = "Limited evidence (fewer than {n} answered questions)"
SOURCE_DELETED_LABEL = "source file deleted"
