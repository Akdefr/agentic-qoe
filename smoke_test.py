"""
Step 1 before anything else: prove the key works, in isolation.

Run this BEFORE wiring ADK into the POC. If it fails you have exactly one thing to debug
(credentials). Skip it and a failure in run_demo.py could be your key, your ADK version,
the Runner API, or your adapter -- four variables at once.

    pip install google-genai python-dotenv
    # key in ./.env, or point at it:
    #   $env:QOE_ENV_FILE = "C:\\path\\with space\\.env"
    python smoke_test.py
"""
import os, sys


def _load_env() -> str:
    """Load .env from QOE_ENV_FILE, else ./.env. Returns a description of the source."""
    path = os.getenv("QOE_ENV_FILE") or os.path.join(os.path.dirname(__file__), ".env")
    try:
        from dotenv import load_dotenv
    except ImportError:
        return "shell environment only (python-dotenv not installed)"
    if os.path.exists(path):
        # utf-8-sig, not utf-8: a .env saved from Notepad carries a BOM, which binds to the
        # first key as '﻿GOOGLE_API_KEY' and makes os.getenv() return None even though
        # the file parsed fine. That failure reads as a missing key and costs an hour.
        # No-op on BOM-less files, so it is unconditional.
        load_dotenv(path, encoding="utf-8-sig")
        return f".env at {path}"
    return f"shell environment only (no file at {path})"


def main() -> int:
    source = _load_env()
    print(f"[env] source: {source}")

    key = os.getenv("GOOGLE_API_KEY")
    if not key:
        print("FAIL: GOOGLE_API_KEY not found.")
        print("  - If using a .env, confirm the line reads exactly:  GOOGLE_API_KEY=...")
        print("    (no quotes, no spaces around '=', no 'export')")
        print("  - If the file lives outside the project, set QOE_ENV_FILE to its full path,")
        print("    INCLUDING the real extension. Notepad saves '.env' as '.env.txt' and")
        print("    Explorer hides it, so the path you see is not the path on disk.")
        return 1
    print(f"[env] key loaded: {key[:6]}...{key[-4:]}  (len={len(key)})")
    if key.startswith(("'", '"')) or key.endswith(("'", '"')):
        print("WARN: key appears to be wrapped in quotes — remove them from the .env line.")

    try:
        from google import genai
    except ImportError:
        print("FAIL: pip install google-genai")
        return 1

    # Two different failures live here, and they look alike from the outside:
    #   - a retired model (gemini-2.0-flash) 429s with 'limit: 0' -- no allocation exists
    #   - a current model can 429 with 'limit: 20' -- a real but tiny per-DAY allocation
    # Free-tier quota is per model and the newest models get the least of it, so pin a
    # model with headroom rather than tracking a '-latest' alias into whichever bucket
    # Google most recently shipped.
    model = os.getenv("QOE_MODEL", "gemini-3.5-flash-lite")
    print(f"[api] calling {model} ...")
    try:
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(
            model=model, contents="Reply with exactly the word: OK"
        )
    except Exception as e:
        print(f"FAIL: API call rejected -> {type(e).__name__}: {e}")
        print("Common causes:")
        print("  - key restricted to the wrong API (should allow the Gemini API)")
        print("  - restrictions still propagating (can take ~5 minutes)")
        print("  - 429 with 'limit: 0' means this model has NO free-tier allocation --")
        print("    a retired pinned version, not exhausted quota. Try QOE_MODEL=")
        print("    gemini-flash-latest or gemini-flash-lite-latest.")
        print("  - 404 'no longer available' means the model is gone; note that")
        print("    models.list() still advertises some models the API will not serve.")
        print("  - genuinely exhausted quota (free tier ~15 req/min, ~1500/day)")
        return 1

    print(f"[api] model replied: {resp.text.strip()!r}")
    print("\nPASS - credentials work. Now you can wire in ADK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
