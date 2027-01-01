-- AI StudyMate SQLite schema (PRD/TRD section 5 - Data design)
-- All IDs are human-readable sequential identifiers (doc001, workspace001, ...).
-- Foreign keys are enforced per connection; statements run inside transactions.

PRAGMA foreign_keys = ON;

-- Sequential ID generator shared by all entities.
CREATE TABLE IF NOT EXISTS counters (
    name  TEXT PRIMARY KEY,
    value INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS documents (
    document_id  TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    file_name    TEXT NOT NULL,
    file_hash    TEXT NOT NULL,
    total_pages  INTEGER NOT NULL,
    status       TEXT NOT NULL,
    uploaded_at  TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (workspace_id, file_hash)
);
CREATE INDEX IF NOT EXISTS idx_documents_workspace ON documents(workspace_id);
CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(workspace_id, file_hash);

CREATE TABLE IF NOT EXISTS topics (
    topic_id    TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    topic_name  TEXT NOT NULL,
    UNIQUE (workspace_id, topic_name)
);
CREATE INDEX IF NOT EXISTS idx_topics_workspace ON topics(workspace_id);

CREATE TABLE IF NOT EXISTS quizzes (
    quiz_id     TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    difficulty  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_quizzes_workspace ON quizzes(workspace_id);

CREATE TABLE IF NOT EXISTS questions (
    question_id   TEXT PRIMARY KEY,
    quiz_id       TEXT NOT NULL REFERENCES quizzes(quiz_id) ON DELETE CASCADE,
    topic_id      TEXT REFERENCES topics(topic_id),
    question_type TEXT NOT NULL,
    question_text TEXT NOT NULL,
    options_json  TEXT,
    correct_answer TEXT,
    rubric_json   TEXT,
    explanation   TEXT,
    sources_json  TEXT,
    max_marks     REAL NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_questions_quiz ON questions(quiz_id);
CREATE INDEX IF NOT EXISTS idx_questions_topic ON questions(topic_id);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    attempt_id    TEXT PRIMARY KEY,
    quiz_id       TEXT NOT NULL REFERENCES quizzes(quiz_id) ON DELETE CASCADE,
    workspace_id  TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    total_marks   REAL NOT NULL,
    obtained_marks REAL NOT NULL,
    completed_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_attempts_workspace ON quiz_attempts(workspace_id);
CREATE INDEX IF NOT EXISTS idx_attempts_quiz ON quiz_attempts(quiz_id);

CREATE TABLE IF NOT EXISTS quiz_responses (
    response_id    TEXT PRIMARY KEY,
    attempt_id     TEXT NOT NULL REFERENCES quiz_attempts(attempt_id) ON DELETE CASCADE,
    question_id    TEXT NOT NULL REFERENCES questions(question_id) ON DELETE CASCADE,
    student_answer TEXT,
    is_correct     INTEGER NOT NULL DEFAULT 0,
    marks_awarded  REAL NOT NULL DEFAULT 0,
    feedback       TEXT
);
CREATE INDEX IF NOT EXISTS idx_responses_attempt ON quiz_responses(attempt_id);

CREATE TABLE IF NOT EXISTS flashcards (
    flashcard_id  TEXT PRIMARY KEY,
    workspace_id  TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
    topic_id      TEXT REFERENCES topics(topic_id),
    front_text    TEXT NOT NULL,
    back_text     TEXT NOT NULL,
    sources_json  TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_flashcards_workspace ON flashcards(workspace_id);
