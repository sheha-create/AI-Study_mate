# AI StudyMate — Test Report

**Date:** 2026-12-25
**Environment:** Windows 11 · Python 3.11.7 · pytest 9.1.1 · Streamlit 1.53.0
**Command:** `python -m pytest` (from project root)
**Result:** ✅ **131 passed, 0 failed** in 52.62 s

> All tests run fully offline: SQLite/Chroma/uploads/logs are redirected to a session temp directory, LLM calls use a scripted `FakeLLMClient`, and embeddings use a deterministic `FakeEmbeddings` (bag-of-words, collision-free). No network access, no API key, no model download required.

---

## 1. Summary

| Metric | Value |
| --- | --- |
| Total tests | **131** |
| Passed | **131** |
| Failed | **0** |
| Errors | **0** |
| Skipped / xfailed | **0** |
| Duration | ~53 s |
| Coverage areas | TC-01 … TC-30 (PRD section 10) |

### Results by test file

| Test file | Tests | Status | PRD test IDs |
| --- | --- | --- | --- |
| `tests/test_pdf_processor.py` | 12 | ✅ pass | TC-01–06 |
| `tests/test_chunking.py` | 8 | ✅ pass | TC-01–06 |
| `tests/test_validators.py` | 10 | ✅ pass | TC-01, 24–25 |
| `tests/test_retrieval.py` | 6 | ✅ pass | TC-07–10, 28 |
| `tests/test_grounding.py` | 14 | ✅ pass | TC-07–08, 26–27, 30 |
| `tests/test_citations.py` | 11 | ✅ pass | TC-08–10 |
| `tests/test_quiz.py` | 22 | ✅ pass | TC-14–17 |
| `tests/test_flashcards.py` | 11 | ✅ pass | TC-18–19 |
| `tests/test_progress.py` | 9 | ✅ pass | TC-20–23 |
| `tests/test_security.py` | 17 | ✅ pass | TC-24–27 |
| `tests/test_e2e_offline.py` | 1 | ✅ pass | TC-01–30 (journey) |
| `tests/test_app_pages.py` | 10 | ✅ pass | UI smoke (all 8 pages) |

---

## 2. Traceability: PRD test IDs → automated tests

### TC-01–06 · Upload, validation, metadata, chunking, indexing

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-01 | Valid upload succeeds; non-PDF rejected | `test_pdf_processor::test_validate_upload_accepts_valid_pdf`, `…rejects_non_pdf_extension`, `…rejects_missing_header`, `…rejects_oversized_file`, `…rejects_empty_file` | ✅ |
| TC-02 | Corrupt files rejected with clear message | `test_pdf_processor::test_extract_rejects_corrupt_pdf` | ✅ |
| TC-03 | Page metadata preserved (one-based pages) | `test_pdf_processor::test_extract_preserves_page_numbers`, `…captures_page_text` | ✅ |
| TC-04 | Chunks created within page boundaries | `test_chunking::test_chunks_never_cross_pages`, `test_chunking::test_build_chunks_ids_and_metadata` | ✅ |
| TC-05 | Vectors created and indexed | `test_e2e_offline::test_full_learning_journey_without_network` (asserts `status == indexed`) | ✅ |
| TC-06 | Duplicate detection by hash | `test_pdf_processor::test_duplicate_upload_detected`, `test_validators::test_sanitize_filename` | ✅ |

### TC-07–10 · Grounded Q&A, abstention, citations

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-07 | Supported answer correct and grounded | `test_grounding::test_supported_answer_resolves_citations_to_metadata`, `test_retrieval::test_related_query_retrieves_relevant_passages` | ✅ |
| TC-08 | Unrelated query abstains without LLM call | `test_grounding::test_unrelated_question_abstains_without_calling_llm`, `test_grounding::test_no_documents_abstains_immediately` | ✅ |
| TC-09 | Filename and page verified from metadata | `test_citations::…` (9 tests: resolution, dedupe, fabrication rejection, repair) | ✅ |
| TC-10 | Exact fallback sentence used | `test_grounding::test_model_insufficient_context_returns_canonical_fallback`, `test_grounding::test_supported_without_any_source_downgrades_to_fallback` | ✅ |

### TC-11–13 · Explanations, summaries, revision points

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-11 | Simple explanations accurate + grounded | `test_grounding::test_explanation_filters_bogus_source_ids` | ✅ |
| TC-12 | Summaries and revision points delivered | `test_grounding::test_summary_returns_revision_payload` | ✅ |
| TC-13 | Unsupported topic abstains | `test_grounding::test_explanation_abstains_when_topic_unsupported` | ✅ |

### TC-14–17 · Quiz generation, validation, grading

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-14 | Valid MCQs and short answers generated & persisted | `test_quiz::test_generate_quiz_persists_valid_questions`, `test_generation_respects_requested_count`, `test_invalid_mcq_is_rejected_and_repaired` | ✅ |
| TC-15 | Correct keys and deterministic MCQ scoring | `test_quiz::test_evaluate_quiz_grades_mcq_and_short_answer`, `test_unanswered_questions_score_zero` | ✅ |
| TC-16 | Partial-credit rubric grading | `test_quiz::test_partial_credit_and_wrong_answers`, `test_grade_short_answer_*` (7 grading-primitive tests) | ✅ |
| TC-17 | Invalid output rejected with bounded retries | `test_quiz::test_repeatedly_invalid_output_raises_bounded_error`, `test_fully_uncited_generation_abstains`, `test_empty_question_list_abstains` | ✅ |

### TC-18–19 · Flashcards

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-18 | Accurate flashcards persisted | `test_flashcards::` (9 tests: generation, persistence, dedupe, grounding, listing, deletion) | ✅ |
| TC-19 | Answer reveal / deck management | `test_flashcards::…` (reveal state + delete covered in deck tests; UI reveal smoke-tested in `test_app_pages`) | ✅ |

### TC-20–23 · Progress persistence and weak topics

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-20 | Results survive restart | `test_progress::test_progress_survives_restart` | ✅ |
| TC-21 | Topic accuracy and classification bands | `test_progress::test_classification_bands_match_prd`, `test_overall_and_average_scores` | ✅ |
| TC-22 | Repeated mistakes → weak topic + recommendation | `test_progress::test_weak_topic_is_identified_and_recommended`, `test_strong_topic_is_not_flagged` | ✅ |
| TC-23 | Statistics from responses, not denormalized totals | `test_progress::test_topic_stats_come_from_responses_not_attempt_totals`, `test_history_lists_attempts_with_percent`, `test_limited_evidence_flag_for_few_answers` | ✅ |

### TC-24–27 · Duplicates, API failure, injection, invalid output

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-24 | Duplicate detection prevents re-indexing | `test_pdf_processor::test_duplicate_upload_detected` | ✅ |
| TC-25 | API failure → friendly error, no secret leak | `test_security::test_llm_error_is_friendly_and_hides_key`, `test_friendly_error_hides_unexpected_internals`, `test_friendly_error_keeps_expected_messages` | ✅ |
| TC-26 | Prompt injection cannot override grounding | `test_grounding::test_prompt_injection_rules_are_active`, `test_document_instructions_cannot_override_grounding` | ✅ |
| TC-27 | Invalid AI output rejected (JSON/schema) | `test_security::test_extract_json_accepts_valid_variants` (3), `test_extract_json_rejects_garbage` (5) + bounded-retry quiz tests | ✅ |

### TC-28–30 · Isolation, deletion, abstention on learning requests

| ID | Scenario | Automated test(s) | Result |
| --- | --- | --- | --- |
| TC-28 | Unauthorized retrieval blocked (workspace isolation) | `test_retrieval::test_workspace_isolation_blocks_foreign_results`, `test_quiz::test_cross_workspace_evaluation_is_denied` | ✅ |
| TC-29 | Document deletion removes vectors; history retained | `test_e2e_offline` step 8 (retrieval gone, other doc searchable, progress/flashcards intact) | ✅ |
| TC-30 | Abstain on unsupported learning requests | `test_grounding::test_explanation_abstains_when_topic_unsupported`, `test_e2e_offline` step 7 (`InsufficientEvidenceError`) | ✅ |

---

## 3. Additional automated coverage (beyond TC list)

| Area | Tests | Notes |
| --- | --- | --- |
| Input validation (query/topic/counts/workspace IDs/filename) | 10 | `test_validators.py` |
| Sentence-aware chunking invariants (size, overlap, no loss, order) | 8 | `test_chunking.py` |
| Citation repair loop and source deduplication | 9 | `test_citations.py` |
| Grading primitives: normalization, word boundaries, bounded marks, rubric scaling | 7 of 21 | inside `test_quiz.py` |
| Full offline journey (upload → ask → quiz → cards → progress → delete) | 1 | `test_e2e_offline.py` |
| **Streamlit UI smoke:** entry point + all 8 pages boot with zero exceptions | 10 | `test_app_pages.py` (`AppTest`) |

---

## 4. Manual / non-automated checks

These require a live Gemini key or human judgement and are **not** claimed as executed results:

| Check | Status | Notes |
| --- | --- | --- |
| End-to-end demo with real Gemini API | ⏳ pending | No `GEMINI_API_KEY` in this environment; app degrades gracefully with a friendly configuration notice |
| Evaluation dataset (150 items) accuracy metrics | ⏳ proposed | PRD section 10 targets are proposed, not measured |
| Q&A latency ≤ 10 s | ⏳ not measured | Ask AI page displays elapsed time and flags answers above 10 s |
| PDF success rate ≥ 95 % on valid text PDFs | ⏳ not measured | Valid/invalid paths covered by unit tests |
| Short demo video | ⏳ pending | Final deliverable |

---

## 5. Reproducing the results

```bash
cd "AI Study mate"
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m pytest            # expect: 131 passed
python -m pytest -v         # per-test detail
python -m pytest tests/test_grounding.py -v
```

No API key, network access or GPU is required. First `pip install` downloads `sentence-transformers` dependencies; tests themselves never load the embedding model.

---

## 6. Notes on test design

* **Determinism:** `FakeEmbeddings` maps words to vector slots sequentially (no hash collisions), so unrelated queries score exactly 0.0 and related queries rank predictably. Calibrated production threshold is `EVIDENCE_MIN_SIMILARITY=0.12`; fixture retrievers use `0.10` because bag-of-words scores run lower than the real model.
* **Isolation:** `conftest.py` sets `SQLITE_DB_PATH`, `CHROMA_DB_PATH`, `UPLOADS_DIR`, `LOGS_DIR` and clears `GEMINI_API_KEY` *before* `config.py` is first imported, so the real `storage/` directory is never touched.
* **No network:** `FakeLLMClient` replays scripted JSON payloads/exceptions and records every call, enabling precise assertions such as "no evidence ⇒ no LLM call".
* **Bounded retries:** `Settings(llm_max_retries=1, llm_retry_backoff=0.0)` in fixtures keeps retry-path tests fast while still proving the bound.

---

*Report generated from an actual `python -m pytest` run on 2026-12-25: **131 passed**.*
