# 📚 AI StudyMate

**Document Q&A + Learning Companion** — turn your study PDFs into source-backed answers, simple explanations, revision summaries, quizzes and flashcards, then track your weak topics.

Built with **Python 3.11 · Streamlit · Gemini Flash · ChromaDB · Sentence Transformers · PyMuPDF · SQLite**.

---

## ✨ Features

| Module | Page | What it does |
| --- | --- | --- |
| 📄 My Documents | `pages/2_My_Documents.py` | Upload PDFs, extract pages, chunk, embed and index them |
| 💬 Ask AI | `pages/3_Ask_AI.py` | Grounded Q&A with **filename + page citations** |
| 💡 Understand Concepts | `pages/4_Understand_Concepts.py` | Simple explanations, definitions and labelled examples |
| 📝 Summaries & Revision | `pages/5_Summaries_Revision.py` | Topic overviews, key concepts and downloadable revision sheets |
| 🧪 Quiz Zone | `pages/6_Quiz_Zone.py` | MCQs and short answers, graded with feedback and partial credit |
| 🃏 Flashcards | `pages/7_Flashcards.py` | Question-and-answer cards with reveal for active recall |
| 📈 My Progress | `pages/8_My_Progress.py` | Scores, weak topics and practice recommendations |

**Grounding (FR-06):** every factual answer is restricted to retrieved passages. Unsupported questions abstain with the exact PRD fallback sentence:

> *The uploaded study materials do not contain sufficient information to answer this question. Please upload a relevant document or ask a question related to the available materials.*

---

## 🚀 Quick start

```bash
# 1. Clone and enter the project
git clone <repo-url> && cd "AI Study mate"

# 2. Create a virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate    # macOS/Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your API key
copy .env.example .env         # Windows (or: cp .env.example .env)
#    edit .env and set GEMINI_API_KEY=your_key_here

# 5. Run the app
streamlit run app.py
```

The app opens at **http://localhost:8501**.

> **No API key?** Uploads, search, abstention and the progress dashboard all work fully offline. Only LLM-backed generation (answers, explanations, summaries, quizzes, flashcards) needs `GEMINI_API_KEY`. Get a free key at [Google AI Studio](https://aistudio.google.com/apikey).

---

## ⚙️ Configuration

All settings come from environment variables (optionally via `.env`). See [`.env.example`](.env.example) for the full list.

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | *(empty)* | Gemini API key for generation |
| `LLM_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Local embedding model (384-dim) |
| `CHROMA_DB_PATH` | `storage/chroma_db` | Vector store location |
| `SQLITE_DB_PATH` | `storage/studymate.db` | SQLite database location |
| `MAX_FILE_SIZE_MB` | `20` | Per-file upload limit |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `200` / `40` | Chunking parameters (tokens) |
| `TOP_K` | `5` | Passages retrieved per query |
| `EVIDENCE_MIN_SIMILARITY` | `0.12` | Calibrated abstention similarity floor |

---

## 🗂️ Project structure

```
app.py                    # Entry point (navigation + page config)
pages/                    # Streamlit multipage UI (8 pages)
services/                 # Business logic: PDF, chunking, embeddings,
                          #   vector store, retriever, LLM, RAG, citation
                          #   validation, quiz, flashcards, progress
database/                 # schema.sql, db_connection.py, repository.py
models/                   # Pydantic contracts (document, response, quiz)
prompts/                  # Shared grounding rules + task prompts
utils/                    # constants, validators, error handler, logger, UI helpers
assets/                   # logo.svg, styles.css
storage/                  # uploads, chroma_db, studymate.db, logs (git-ignored)
tests/                    # 131 automated tests (TC-01 … TC-30)
docs/                     # PRD, TRD, architecture, test report
sample_documents/         # Sample PDFs for manual testing
.streamlit/config.toml     # Theme and server settings
.env.example              # Environment template
config.py                 # Central Settings dataclass
requirements.txt          # Pinned dependencies
```

---

## 🧪 Testing

```bash
python -m pytest                 # run the full suite (131 tests)
python -m pytest tests/test_grounding.py -v
python -m pytest -k "citation"   # filter by keyword
```

The suite covers upload validation, chunking, retrieval, grounding/abstention, citation validation, quiz grading, flashcards, progress analytics, security (secret redaction, prompt injection, invalid output) and an offline end-to-end journey. See [`docs/test_report.md`](docs/test_report.md) for actual results.

Streamlit pages are smoke-tested with `AppTest` — every page must boot with zero exceptions.

---

## 🔒 Security

* **Secrets** live only in `.env` (git-ignored); errors never expose API keys, SQL or stack traces.
* **Workspace isolation:** every SQL and vector query is filtered by `workspace_id` (TC-28).
* **Prompt injection:** document content is delimited as untrusted data; only retrieved chunk IDs may be cited.
* **Invalid AI output:** Pydantic validation with bounded retries; fabricated citations trigger one repair, then abstention.
* **SQL injection:** parameterized queries only, foreign keys enforced, writes wrapped in transactions.

---

## 📄 Documentation

| Document | Description |
| --- | --- |
| [`docs/PRD.md`](docs/PRD.md) | Product requirements and acceptance criteria |
| [`docs/TRD.md`](docs/TRD.md) | Technical design, architecture, data model, AI contracts |
| [`docs/architecture.md`](docs/architecture.md) | Architecture diagrams and data flow |
| [`docs/test_report.md`](docs/test_report.md) | Actual test results (TC-01 … TC-30) |

---

## 📜 License

Project material for a **Generative AI Internship**. Source brief: *AI StudyMate — Document Q&A + Learning Companion*, pp. 1–3.
