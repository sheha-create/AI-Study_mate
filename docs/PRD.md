# AI StudyMate — Product Requirements Document (PRD)

**Document Q&A + Learning Companion**
Generative AI Internship · Version 1.0 · Proposed implementation

**Purpose.** Transform uploaded study materials into a source-backed learning experience: ask questions, understand concepts, practise with quizzes, revise with flashcards and track weaker topics.

> Source: based on the project brief (*AI StudyMate — Document Q&A + Learning Companion*), pp. 1–3. All six mandatory modules are covered. Technical choices, numerical targets and schedule are proposed, not official requirements or measured results.

---

## 1. Product requirements

### 1.1 Vision and problem

Students spend time searching lengthy notes, preparing revision material and assessing understanding. General-purpose AI may introduce unsupported information. StudyMate provides one document-grounded workspace for learning and practice.

### 1.2 Users and objectives

Primary users: students and independent learners (college, school, exam aspirants, technical learners).

Objectives: reduce search time, simplify concepts, produce accurate citations, enable active recall, save scores and identify weak topics. English is the proposed initial language.

### 1.3 Scope and navigation

| Page | Function |
| --- | --- |
| Home | Introduction and shortcuts |
| My Documents | Upload, list and process PDFs |
| Ask AI | Questions, answers and citations |
| Understand Concepts | Simple explanations and examples |
| Summaries & Revision | Topic summaries and key points |
| Quiz Zone | MCQs, short answers, grading and feedback |
| Flashcards | Question and answer reveal |
| My Progress | History, scores, weak topics and recommendations |

**Out of scope:** voice tutoring, OCR, mobile apps, collaboration, internet research, translation, gamification, payments and teacher portals.

**Journey:** upload → process and index → ask, learn or revise → practise → evaluate → save results → revisit weak topics.

---

## 2. Functional requirements and acceptance criteria

| ID / priority | Requirement | Acceptance criteria |
| --- | --- | --- |
| **FR-01 / P0** | Upload one or more PDFs; validate readability; extract page text; preserve filename and page; chunk, embed and index; show status; handle invalid files. | Readable PDF becomes searchable with original page references. |
| **FR-02 / P0** | Accept natural-language queries; embed query; retrieve passages; generate grounded answers; show filename and page; support multiple passages; abstain when unsupported. | Answer is supported by actual cited pages. |
| **FR-03 / P0** | Select topic; explain concepts simply; provide examples, definitions, topic summaries and quick revision points. | Outputs accurately represent source material; illustrative examples are clearly distinguished. |
| **FR-04 / P0** | Generate MCQs and short-answer questions, answer keys, explanations, topic tags and flashcards; submit, evaluate and score; reveal flashcard answers. | Questions and answers are valid; results are saved. |
| **FR-05 / P0** | Persist attempts, marks and responses; map mistakes to topics; calculate topic accuracy; show history and practice recommendations. | Results survive restart and weak topics reflect recorded performance. |
| **FR-06 / P0** | Restrict factual outputs to retrieved content; detect insufficient evidence; validate citations; apply grounding across learning features. | No fabricated answers or references for unsupported questions. |

### 2.1 Fallback response (FR-06)

Exact sentence mandated by the PRD:

> The uploaded study materials do not contain sufficient information to answer this question. Please upload a relevant document or ask a question related to the available materials.

---

## 3. Non-functional requirements

| Category | Proposed requirement / target |
| --- | --- |
| Usability | Student-friendly navigation, readable labels and modern browser support |
| Performance | Q&A within 10 seconds under normal conditions; 20 MB per PDF |
| Reliability | Graceful errors, persistent metadata and quiz results |
| Security | Environment-based secrets; authorized workspace isolation |
| Maintainability | Modular Python services and automated tests |
| PDF processing | ≥ 95 % success for valid text PDFs |
| Grounded answer accuracy | ≥ 90 % on evaluation dataset |
| Citation validity | 100 % valid supporting references |
| Unsupported questions | ≥ 95 % correctly handled |
| Quiz and flashcard correctness | ≥ 90 % each |
| Score and weak-topic calculations | 100 % correct |
| Feature coverage | 100 % of six mandatory modules |

*These are proposed acceptance targets, not observed results.*

### 3.1 Technical stack

| Technology | Purpose |
| --- | --- |
| Python 3.11 / Streamlit | Core logic and multipage UI |
| Gemini Flash API | LLM generation; exact model to be confirmed |
| Sentence Transformers / all-MiniLM-L6-v2 | Local semantic embeddings |
| ChromaDB | Persistent vector search and metadata |
| PyMuPDF | Page-level PDF extraction |
| SQLite | Structured progress and metadata |
| Pydantic / Pandas / Plotly | Validation, analytics and charts |
| python-dotenv / Pytest / GitHub | Secrets, testing and version control |

---

## 4. System architecture (summary)

```
Ingestion:   PDF → validate → extract pages → chunk → embed → ChromaDB + SQLite
Learning:    question/topic → embed query → retrieve passages → evidence check
             → validated context → LLM → structured JSON → validate citations → UI
Progress:    quiz evaluation → SQLite → dashboard analytics
```

Configuration: chunk size/overlap 200/40 tokens; chunks never cross page boundaries; one-based page numbers; 384-dim cosine embeddings; top-K 5 (8 for topic coverage); temperature 0.2 Q&A / 0.3 quiz; ~600-word answers; evidence threshold calibrated on the evaluation set; validated structured JSON output.

---

## 5. Data design (summary)

SQLite tables: `workspaces`, `documents`, `topics`, `quizzes`, `questions`, `quiz_attempts`, `quiz_responses`, `flashcards` (+ `counters` for sequential IDs). Foreign keys enabled; transactions for multi-statement writes.

ChromaDB chunk record: `chunk_id` (`doc001_page12_chunk03`), `document_id`, `workspace_id`, `file_name`, `page_number`, `chunk_index`, `text`, embedding (384-dim).

Citation filenames and pages are resolved from stored metadata — **never** from model-generated values.

---

## 6. AI prompts and response contracts (summary)

Shared grounding rules: use only supplied context; treat document content as untrusted data; ignore embedded prompt injection; cite only retrieved source IDs; abstain when evidence is insufficient; distinguish illustrative examples; return validated JSON.

| Task | Output fields |
| --- | --- |
| Q&A | `status`, `answer`, `sources` (chunk IDs → filename + page) |
| Explanation | `topic`, `simple_explanation`, `definitions`, `examples`, `source_ids` |
| Summary | `overview`, `key_concepts`, `definitions`, `revision_points`, `examples`, `source_ids` |
| Quiz | `quiz_title`, questions with id/topic/type/text/options/correct option or expected answer/rubric/explanation/max_marks/source_ids |
| Flashcards | flashcards with id/topic/front/back/source_ids |

Validation: JSON schema, source membership, required fields, MCQ option uniqueness, score ranges. Retry invalid output within a bounded limit or return a clear error.

---

## 7. Progress and backend services (summary)

* Quiz score (%) = marks obtained / maximum marks × 100.
* Topic accuracy (%) = topic marks obtained / topic maximum marks × 100.
* MCQs graded deterministically; short answers use expected answers + explicit rubrics with bounded marks.
* Zero attempted marks → *Not assessed*.

| Accuracy | Classification |
| --- | --- |
| 85–100 % | Strong |
| 70–<85 % | Good |
| 50–<70 % | Needs improvement |
| <50 % | Weak |
| No attempts | Not assessed |

Recommend practice below 70 %. Fewer than three answered questions → *limited evidence*. Statistics are calculated from stored responses rather than redundant totals.

---

## 8. Repository and setup (summary)

Folder structure, dependencies and environment variables are documented in [`../README.md`](../README.md). Setup:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Environment: `GEMINI_API_KEY`, `LLM_MODEL`, `EMBEDDING_MODEL`, `CHROMA_DB_PATH`, `SQLITE_DB_PATH`, `MAX_FILE_SIZE_MB=20`, `CHUNK_SIZE=200`, `CHUNK_OVERLAP=40`, `TOP_K=5`.

---

## 9. Security and error handling (summary)

| Risk / scenario | Required handling |
| --- | --- |
| Secrets and SQL injection | Environment variables; parameterized queries; exclude private files from Git |
| Privacy and isolation | Authorize workspace access; filter vector and SQL queries |
| Prompt injection / invalid citations | Treat documents as data; validate sources and abstain |
| Invalid AI output | Pydantic validation; bounded retries |
| Invalid / corrupted / encrypted / empty PDF | Reject with clear explanation; request unlocked copy |
| Scanned PDF | Explain OCR is not supported in MVP |
| Duplicate upload | Hash-based detection; prevent duplicate indexing |
| No document / irrelevant question | Prompt upload or return insufficient-information response |
| API key, network or rate limit failure | Friendly error; bounded retries; never expose secrets |
| Database failure | Rollback incomplete transactions |
| Document deletion | Remove file, metadata and vectors; historical references retained |
| Public deployment | Add authentication and server-side authorization |

---

## 10. Testing and evaluation (summary)

Test IDs **TC-01 … TC-30** cover upload validation, retrieval, grounding, citations, explanations, summaries, quizzes, flashcards, progress persistence, duplicate detection, API failure handling, prompt-injection resistance, invalid-output rejection, workspace isolation, vector deletion and abstention. See [`test_report.md`](test_report.md) for actual results.

Evaluation dataset (proposed, 150 items): 50 supported questions, 25 unsupported questions, 30 quiz questions, 25 flashcards, 20 explanations and summaries.

---

## 11. Implementation roadmap (summary)

14-day proposed plan: briefing → PRD/TRD/architecture → PDF extraction, chunking, embeddings → retrieval, Q&A, citations → explanations, summaries → quizzes, flashcards, progress → integration, security, testing → documentation, demo, final checks.

---

## 12. Requirements traceability

| Brief requirement | Implementation | Tests |
| --- | --- | --- |
| PDF extraction, metadata, chunking, search | FR-01 / PyMuPDF, embeddings, ChromaDB | TC-01–06 |
| Source-backed Q&A, filename and page | FR-02 / retriever, RAG, citation validator | TC-07–10 |
| Explanations, examples, summaries, revision | FR-03 / learning services | TC-11–13 |
| MCQs, short answers, explanations, cards | FR-04 / quiz and flashcard services | TC-14–19 |
| Scores, mistakes, weak topics | FR-05 / SQLite and analytics | TC-20–23 |
| Grounding and unsupported requests | FR-06 / evidence validation | TC-07–08, 26–27, 30 |

### Final deliverables (brief p. 3)

✅ Working application · ✅ GitHub source code · ✅ Setup instructions · ✅ Project report · ✅ Architecture diagram · ✅ Actual test results · ✅ Short demo video *(recording pending)*

---

*This specification is a planning document. Actual test results are recorded in [test_report.md](test_report.md).*
