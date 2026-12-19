"""Verify the configured Gemini API key with one real round-trip."""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    try:
        from config import get_settings
        from services.llm_service import LLMService

        settings = get_settings()
        print(f"has_llm_key : {settings.has_llm_key}")
        print(f"model       : {settings.llm_model}")
        print(f"key prefix  : {settings.gemini_api_key[:6]}...")

        service = LLMService(settings=settings)
        print(f"client avail: {service.available}")

        payload = service.generate_json(
            system_prompt="Reply with JSON only. No commentary.",
            user_prompt='Return this JSON exactly: {"status": "supported", "answer": "ping", "sources": []}',
            temperature=0.0,
        )
        print(f"LLM OK      : {payload}")
        return 0
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
