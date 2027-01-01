"""Gemini Flash LLM access with JSON-only output, validation and bounded retries.

Design (PRD sections 6 and 9):
* structured JSON output requested via response_mime_type and parsed defensively;
* Pydantic validation of every payload before it reaches the UI;
* bounded retries with a repair note - never infinite loops;
* friendly errors that never expose the API key.
"""
from __future__ import annotations

import json
import re
import time
from typing import Optional, Protocol, Type, Union

from pydantic import BaseModel, ValidationError as PydanticValidationError

from config import Settings, get_settings
from prompts import repair_note
from utils import constants
from utils.error_handler import LLMError
from utils.logger import get_logger

logger = get_logger("llm")

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_JSON_REPAIR_NOTE = (
    "\n\nYour previous reply was not a valid JSON object. "
    "Return ONLY the JSON object, with no markdown fences and no extra text."
)


class InvalidJSONError(LLMError):
    """The model replied, but not with parseable JSON."""


class LLMClient(Protocol):
    """Anything that can produce a JSON dict from prompts."""

    def generate_json(self, system_prompt: str, user_prompt: str, temperature: float) -> dict:
        ...


def extract_json(text: str) -> dict:
    """Parse a JSON object from model output, tolerating fences/prose."""
    if not text or not text.strip():
        raise InvalidJSONError(constants.ERROR_MESSAGES["llm_invalid_output"])
    candidate = text.strip()
    fenced = _FENCE_RE.findall(candidate)
    if fenced:
        candidate = fenced[0].strip()
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end <= start:
            raise InvalidJSONError(constants.ERROR_MESSAGES["llm_invalid_output"])
        try:
            data = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError as exc:
            raise InvalidJSONError(
                constants.ERROR_MESSAGES["llm_invalid_output"], cause=exc
            ) from exc
    if not isinstance(data, dict):
        raise InvalidJSONError(constants.ERROR_MESSAGES["llm_invalid_output"])
    return data


class GeminiClient:
    """google-genai client for Gemini Flash models."""

    def __init__(
        self,
        api_key: str,
        model: str,
        max_retries: int = 2,
        backoff: float = 0.5,
    ):
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:  # pragma: no cover
            raise LLMError(
                "google-genai is not installed. Run: pip install -r requirements.txt",
                cause=exc,
            ) from exc
        self._types = types
        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.max_retries = max(0, int(max_retries))
        self.backoff = max(0.0, float(backoff))

    def _call(self, system_prompt: str, user_prompt: str, temperature: float) -> str:
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=user_prompt,
                    config=self._types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=temperature,
                        response_mime_type="application/json",
                        max_output_tokens=8192,
                    ),
                )
                text = (response.text or "").strip()
                if not text:
                    raise LLMError(constants.ERROR_MESSAGES["llm_failure"])
                return text
            except LLMError as exc:
                last_error = exc
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "LLM call failed (attempt %d/%d): %s",
                    attempt + 1,
                    self.max_retries + 1,
                    type(exc).__name__,
                )
            if attempt < self.max_retries and self.backoff > 0:
                time.sleep(self.backoff * (attempt + 1))
        if isinstance(last_error, LLMError):
            raise last_error
        raise LLMError(constants.ERROR_MESSAGES["llm_failure"], cause=last_error)

    def generate_json(self, system_prompt: str, user_prompt: str, temperature: float) -> dict:
        return extract_json(self._call(system_prompt, user_prompt, temperature))


ValidatorType = Type[BaseModel]


class LLMService:
    """High-level JSON generation with schema validation and bounded repair."""

    def __init__(self, client: LLMClient | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        if client is None and self.settings.has_llm_key:
            client = GeminiClient(
                api_key=self.settings.gemini_api_key,
                model=self.settings.llm_model,
                max_retries=self.settings.llm_max_retries,
                backoff=self.settings.llm_retry_backoff,
            )
        self.client = client

    @property
    def available(self) -> bool:
        return self.client is not None

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        validator: Optional[ValidatorType] = None,
        max_retries: Optional[int] = None,
    ) -> Union[dict, BaseModel]:
        """Generate and (optionally) validate a JSON payload.

        Retries are bounded: parse failures and schema violations get a repair
        note; transport failures were already retried inside the client.
        """
        if self.client is None:
            raise LLMError(constants.ERROR_MESSAGES["api_key_missing"])

        retries = self.settings.llm_max_retries if max_retries is None else max(0, max_retries)
        prompt = user_prompt
        last_error: LLMError | None = None

        for _ in range(retries + 1):
            try:
                raw = self.client.generate_json(system_prompt, prompt, temperature)
            except InvalidJSONError as exc:
                last_error = exc
                prompt = user_prompt + _JSON_REPAIR_NOTE
                logger.warning("Invalid JSON from model; retrying with repair note")
                continue
            except LLMError:
                raise  # transport/API errors: client already retried
            if validator is None:
                return raw
            try:
                return validator.model_validate(raw)
            except PydanticValidationError as exc:
                problem = str(exc).replace("\n", " ")[:600]
                last_error = LLMError(constants.ERROR_MESSAGES["llm_invalid_output"], cause=exc)
                prompt = user_prompt + repair_note(problem)
                logger.warning("Schema validation failed; retrying: %s", problem[:200])
                continue

        raise last_error or LLMError(constants.ERROR_MESSAGES["llm_failure"])


_llm_service: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Process-wide LLM service singleton."""
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service


def set_llm_service(service: LLMService | None) -> None:
    """Replace the singleton (used by tests to inject a fake client)."""
    global _llm_service
    _llm_service = service
