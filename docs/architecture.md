# AI StudyMate — Architecture

High-level architecture of the implemented application (PRD/TRD sections 4–5).

---

## 1. Component overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        Streamlit UI (app.py + pages/)                  │
│  Home · My Documents · Ask AI · Concepts · Summaries · Quiz · Cards ·   │
│  Progress                                                               │
└──────────────┬──────────────────────────────────────┬───────────────────┘
               │ calls                                │ calls
               ▼                                      ▼
┌──────────────────────────┐            ┌──────────────────────────────┐
│      services/           │            │        database/             │
│  ingestion_service       │───────────▶│  repository (SQL, scoped)    │
│  rag_service (Q&A/exp/   │            │  db_connection + schema.sql  │
│    summary)              │            │  SQLite: documents, topics,  │
│  quiz_service            │            │  quizzes, attempts,          │
│  flashcard_service       │            │  responses, flashcards       │
│  progress_service        │            └──────────────┬───────────────┘
└──────┬───────┬───────┬───┘                           │
       │       │       │                               │
       ▼       ▼       ▼                               │
┌─────────┐ ┌───────────────┐ ┌──────────────────┐     │
│ pdf_    │ │ retriever     │ │ llm_service      │     │
│ processor│ │ + embedding_  │ │ (Gemini Flash,   │     │
│ (PyMuPDF)│ │   service     │ │  JSON + Pydantic)│     │
└────┬────┘ │ (MiniLM-L6-v2)│ └────────┬─────────┘     │
     │      └──────┬────────┘          │               │
     │             ▼                   │               │
     │      ┌──────────────┐           │               │
     │      │ vector_store │           │               │
     │      │  (ChromaDB)  │           │               │
     │      └──────────────┘           │               │
     ▼                                ▼               ▼
┌──────────────┐            ┌─────────────────────────────────┐
│ storage/     │            │ citation_validator (grounding)  │
│  uploads/    │            └─────────────────────────────────┘
│  chroma_db/  │
│  studymate.db│
│  logs/       │
└──────────────┘
```

---

## 2. Ingestion flow (FR-01)

```mermaid
flowchart LR
    A[PDF upload] --> B{Validate\nsize · header · name}
    B -- invalid --> E[Friendly error]
    B -- ok --> C{Duplicate hash?}
    C -- yes --> E
    C -- no --> D[Save file + create record]
    D --> F[Extract page text\nPyMuPDF, one-based pages]
    F --> G[Chunk per page\n200 tokens / 40 overlap]
    G --> H[Embed batches\n384-dim MiniLM]
    H --> I[Index in ChromaDB\n+ metadata]
    I --> J[Mark indexed in SQLite]
    F -.empty.-> K[Scanned PDF message]
    any failure --> L[Cleanup partial artifacts]
```

---

## 3. Learning request flow (FR-02, FR-03, FR-06)

```mermaid
flowchart TD
    Q[Question or topic] --> V[Validate input]
    V --> E[Embed query\nsame model as indexing]
    E --> R[ChromaDB query\nworkspace + optional doc scope]
    R --> T{Similarity ≥ 0.12?}
    T -- no passages --> AB[Abstain: exact fallback sentence\nno LLM call]
    T -- passages --> P[Build prompts\nuntrusted context blocks]
    P --> L[Gemini Flash\nJSON output]
    L --> Y{Pydantic valid?}
    Y -- no --> RN[One bounded repair note] --> L
    Y -- yes --> C{Citations resolve to\nretrieved chunks?}
    C -- fabricated IDs --> RN2[One repair with unknown IDs] --> L
    C -- valid --> D[Resolve filename + page\nfrom stored metadata]
    C -- none valid --> AB
    D --> UI[Display answer + citations]
```

---

## 4. Quiz and progress flow (FR-04, FR-05)

```mermaid
flowchart TD
    T[Topic · count · type · difficulty] --> R[Retrieve topic passages]
    R -->|none| AB[Abstain]
    R --> G[Gemini generates quiz JSON]
    G --> V[Validate: 4 distinct options,\nrubric sums to max_marks]
    V --> GROUND[Drop uncited questions\none repair round]
    GROUND -->|none left| AB
    GROUND --> P[Persist quiz + questions\nSQLite]
    P --> S[Student answers]
    S --> GR[Grade: MCQ deterministic,\nshort answer rubric partial credit]
    GR --> A[Persist attempt + responses]
    A --> PR[ProgressService: topic accuracy,\nweak topics, recommendations]
    PR --> UI[My Progress dashboard\nPandas + Plotly]
```

---

## 5. Workspace isolation (TC-28)

Every request carries a `workspace_id`:

* **SQLite:** `repository.py` appends `WHERE workspace_id = ?` to every read/write.
* **ChromaDB:** `vector_store.query()` always includes `where={"workspace_id": ...}` (plus optional `document_id` filter).
* **Validation:** `validate_workspace_id()` enforces an ID pattern before any query.
* **Deletion:** vectors are removed with `document_id AND workspace_id`.

One workspace can never read or modify another workspace's documents, quizzes or progress.

---

## 6. Grounding and citation resolution

```
retrieved passages ──┐
                     ├──▶ citation_validator ──▶ ResolvedSource(chunk_id, file_name, page_number)
model sources ───────┘         │
                               ├─ unknown chunk_id → repair once → else abstain
                               └─ filename/page always from ChromaDB metadata,
                                  never from model output
```

The same validator backs Q&A (`validate_response`) and filters `source_ids` for explanations, summaries, quizzes and flashcards (`strip_unresolved_source_ids`).

---

## 7. Data stores

| Store | Path (default) | Contents | Git |
| --- | --- | --- | --- |
| SQLite | `storage/studymate.db` | workspaces, documents, topics, quizzes, questions, attempts, responses, flashcards | ignored |
| ChromaDB | `storage/chroma_db/` | chunk text + 384-dim embeddings + citation metadata | ignored |
| Uploads | `storage/uploads/` | original PDF bytes (`<docid>_<name>`) | ignored |
| Logs | `storage/logs/app.log` | rotating application log (1 MB × 3) | ignored |

---

## 8. Technology mapping (PRD section 4)

| PRD component | Implementation |
| --- | --- |
| PyMuPDF extraction + page metadata | `services/pdf_processor.py` |
| Sentence-aware chunking | `services/text_chunker.py` |
| Embedding model | `services/embedding_service.py` |
| ChromaDB vector storage | `services/vector_store.py` |
| SQLite document metadata | `database/` |
| Retriever | `services/retriever.py` |
| Evidence validation → fallback | `services/citation_validator.py` + `rag_service.py` |
| LLM generation | `services/llm_service.py` (Gemini Flash) |
| Q&A / explanations / summaries / flashcards / quizzes | `services/rag_service.py`, `quiz_service.py`, `flashcard_service.py` |
| Quiz evaluation → SQLite → dashboard | `quiz_service.py` → `progress_service.py` → `pages/8_My_Progress.py` |
