"""Boot every page via AppTest and report exceptions (verification script)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

PAGES = [
    "pages/1_Home.py",
    "pages/2_My_Documents.py",
    "pages/3_Ask_AI.py",
    "pages/4_Understand_Concepts.py",
    "pages/5_Summaries_Revision.py",
    "pages/6_Quiz_Zone.py",
    "pages/7_Flashcards.py",
    "pages/8_My_Progress.py",
]


def main() -> int:
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    failures = 0
    entry = len(at.exception)
    print(f"entry app.py -> {entry} exception(s)")
    if entry:
        failures += entry
        print(at.exception[0].message)
    for page in PAGES:
        at.switch_page(page)
        at.run()
        count = len(at.exception)
        print(f"{page} -> {count} exception(s)")
        if count:
            failures += count
            print(at.exception[0].message)
    print("RESULT:", "OK - all pages booted cleanly" if failures == 0 else f"{failures} exception(s)")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
