"""
Step 2 before wiring ADK into the POC: prove the ADK *surface* works, in isolation.

smoke_test.py isolates the credentials. This isolates the framework. Between them, a
failure in run_demo.py has one cause left: the adapter.

The three calls exercised here are the ones qoe/adk_adapter.py depends on and the ones
most likely to move between ADK versions:

    LlmAgent(..., output_schema=...)          - structured output, no tools
    InMemoryRunner(agent=..., app_name=...)   - runner construction
    session_service.create_session(...)       - async session creation
    runner.run_async(user_id=, session_id=, new_message=)

Run it after smoke_test.py passes:

    $env:QOE_ENV_FILE = "C:\\path\\to\\.env.txt"
    python adk_probe.py
"""
import asyncio, json, os, sys


def _load_env() -> None:
    path = os.getenv("QOE_ENV_FILE") or os.path.join(os.path.dirname(__file__), ".env")
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    if os.path.exists(path):
        load_dotenv(path, encoding="utf-8-sig")


async def probe(model: str) -> dict:
    from google.adk.agents import LlmAgent
    from google.adk.runners import InMemoryRunner
    from google.genai import types
    from pydantic import BaseModel, Field

    class Answer(BaseModel):
        city: str = Field(description="the city named in the question")
        country: str = Field(description="the country it is in")

    agent = LlmAgent(
        name="probe",
        model=model,
        instruction="Answer with the city and its country.",
        output_schema=Answer,
        output_key="result",
    )
    runner = InMemoryRunner(agent=agent, app_name="probe_app")

    await runner.session_service.create_session(
        app_name="probe_app", user_id="probe_user", session_id="probe_session"
    )
    message = types.Content(role="user", parts=[types.Part(text="Where is the Eiffel Tower?")])

    final_text = None
    async for event in runner.run_async(
        user_id="probe_user", session_id="probe_session", new_message=message
    ):
        if event.is_final_response() and event.content and event.content.parts:
            final_text = event.content.parts[0].text

    if not final_text:
        raise RuntimeError("no final response event carried text")
    print(f"[adk] raw final text: {final_text!r}")
    return json.loads(final_text)


def main() -> int:
    _load_env()
    if not os.getenv("GOOGLE_API_KEY"):
        print("FAIL: GOOGLE_API_KEY not loaded — run smoke_test.py first.")
        return 1

    import google.adk
    model = os.getenv("QOE_MODEL", "gemini-flash-latest")
    print(f"[adk] version {google.adk.__version__}, model {model}")

    try:
        parsed = asyncio.run(probe(model))
    except Exception as e:
        print(f"FAIL: {type(e).__name__}: {e}")
        print("\nIf this is an API-surface error (unexpected kwarg, missing attribute),")
        print("the installed ADK has moved away from qoe/adk_adapter.py's assumptions.")
        print("Pin the last 1.x release and re-run before editing the adapter.")
        return 1

    print(f"[adk] parsed JSON: {parsed}")
    if not {"city", "country"} <= parsed.keys():
        print("FAIL: output_schema did not constrain the response shape.")
        return 1
    print("\nPASS - LlmAgent + output_schema + InMemoryRunner + run_async all work.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
