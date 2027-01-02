"""Gemini calls must not hang a run, and visitors must not see raw API errors."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engines.direct_gemini import DirectGeminiEngine
from app.engines.gemini_client import _extract_json_block
from app.run_helpers import describe_run_error


@pytest.mark.asyncio
async def test_hanging_call_is_cut_off_and_retried():
    calls = 0

    async def call():
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(30)
        return "ok"

    engine = DirectGeminiEngine(api_key="test_key")
    assert await asyncio.wait_for(engine._with_retry(call, timeout=0.05), timeout=3) == "ok"
    assert calls == 2


@pytest.mark.asyncio
async def test_call_that_always_hangs_raises_timeout():
    async def call():
        await asyncio.sleep(30)

    engine = DirectGeminiEngine(api_key="test_key")
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(engine._with_retry(call, retries=2, timeout=0.05), timeout=3)


@pytest.mark.asyncio
async def test_permanent_error_is_not_retried():
    calls = 0

    async def call():
        nonlocal calls
        calls += 1
        raise ValueError("400 INVALID_ARGUMENT")

    with pytest.raises(ValueError):
        await DirectGeminiEngine(api_key="test_key")._with_retry(call, timeout=1)
    assert calls == 1


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (RuntimeError("429 RESOURCE_EXHAUSTED {'error': {'code': 429}}"), "busy"),
        (RuntimeError("503 UNAVAILABLE overloaded"), "busy"),
        (TimeoutError(), "too long"),
        (RuntimeError("Page.goto: net::ERR_NAME_NOT_RESOLVED at https://x"), "could not finish"),
    ],
)
def test_run_errors_are_plain_and_hide_api_details(exc: Exception, expected: str):
    message = describe_run_error(exc)
    assert expected in message
    assert "{" not in message and "RESOURCE_EXHAUSTED" not in message and "net::" not in message
    assert "Quick Scan" in message


@pytest.mark.asyncio
async def test_cut_off_json_is_retried():
    answers = iter(['{"action": "Tab", "monolo', '{"action": "Tab"}'])

    async def call():
        return _extract_json_block(next(answers))

    assert await DirectGeminiEngine(api_key="test_key")._with_retry(call, timeout=1) == {"action": "Tab"}


@pytest.mark.asyncio
async def test_slow_call_gets_a_backup_and_the_first_answer_wins():
    calls = 0

    async def call():
        nonlocal calls
        calls += 1
        mine = calls
        await asyncio.sleep(5 if mine == 1 else 0.01)
        return mine

    engine = DirectGeminiEngine(api_key="test_key")
    assert await asyncio.wait_for(engine._first_answer(call, backup_after=0.05), timeout=2) == 2
    assert calls == 2


@pytest.mark.asyncio
async def test_fast_call_or_fast_error_starts_no_backup():
    calls = 0

    async def call():
        nonlocal calls
        calls += 1
        if calls > 1:
            raise ValueError("400")
        return "ok"

    engine = DirectGeminiEngine(api_key="test_key")
    assert await engine._first_answer(call, backup_after=1) == "ok"
    with pytest.raises(ValueError):
        await engine._first_answer(call, backup_after=1)
    assert calls == 2


@pytest.mark.asyncio
async def test_empty_answer_is_asked_again_and_is_not_a_blocked_user():
    """An empty answer once became the result "blocked" in step 1."""
    from types import SimpleNamespace as NS

    from app.models import DOMProbeFacts, PersonaId

    answers = [NS(id="a", steps=[], output_text=""), NS(id="b", steps=[], output_text="BLOCKED: I cannot tell the dates apart.")]

    class Interactions:
        async def create(self, **_kwargs):
            return answers.pop(0)

    engine = DirectGeminiEngine(api_key="test_key")
    engine._client = NS(aio=NS(interactions=Interactions()))  # type: ignore[assignment]
    action = await engine.next_action(
        persona=PersonaId.COLOR_BLIND, goal="Book", step_number=1, max_steps=11, history=[], probe=DOMProbeFacts(url="/", title="t"),
        visual_jpeg=b"x", previous_interaction_id=None, previous_call=None, action_feedback="", on_activity=None,
    )
    assert (action.kind, action.monologue) == ("blocked", "I cannot tell the dates apart.")
    assert answers == []


@pytest.mark.asyncio
async def test_repair_without_code_is_asked_again():
    """A repair with a summary and no code was once applied, and the user stayed blocked."""
    import json
    from types import SimpleNamespace as NS

    from app.models import DOMProbeFacts, DOMProbeIssue, PatchAnswer, PersonaId

    assert {"barriers", "css_patch", "js_patch"} <= set(PatchAnswer.model_json_schema()["required"])

    words = {"summary": "s", "expected_impact": "e"}
    answers = [words, words | {"barriers": [], "css_patch": " ", "js_patch": ""}, words | {"barriers": [], "css_patch": "a { color: #000; }", "js_patch": ""}]

    class Models:
        async def generate_content(self, **_kwargs):
            return NS(text=json.dumps(answers.pop(0)))

    engine = DirectGeminiEngine(api_key="test_key")
    engine._client = NS(aio=NS(models=Models()))  # type: ignore[assignment]
    probe = DOMProbeFacts(issues=[DOMProbeIssue(wf_id="wf-1", selector="a", tag="a", kind="low_contrast", detail="d")])
    patch = await engine.synthesize_patch(persona=PersonaId.VOICE_CONTROL, goal="g", probe=probe, steps=[], failing_jpeg=None)
    assert patch.css_patch == "a { color: #000; }"
    assert not answers


@pytest.mark.asyncio
async def test_a_part_of_a_source_file_never_becomes_a_source_change():
    """A pull request replaces the whole file, so an empty or shortened answer would delete code."""
    import json
    from types import SimpleNamespace as NS

    from app.git_pr import build_source_diff
    from app.models import PatchProposal, SourceDiffRequest

    source = "<main>\n" + "<p>Text that must stay.</p>\n" * 20 + "<div>Pay</div>\n</main>\n"
    fixed = source.replace("<div>Pay</div>", "<button>Pay</button>")
    full = json.dumps({"patched_content": fixed, "commit_message": "fix: pay button"})
    short = json.dumps({"patched_content": "<main>\n<!-- the rest is the same -->\n<button>Pay</button>\n</main>"})
    answers: list[str] = []

    class Models:
        async def generate_content(self, **_kwargs):
            return NS(text=answers.pop(0))

    engine = DirectGeminiEngine(api_key="test_key")
    engine._client = NS(aio=NS(models=Models()))  # type: ignore[assignment]
    patch = PatchProposal(summary="s", expected_impact="e", barriers=[], css_patch="a{}", js_patch="")
    request = SourceDiffRequest(source_code=source, file_path="pay.tsx", patch=patch)

    for bad in (short, "{}", full[:80]):
        answers[:] = [bad, full]
        result = await build_source_diff(request, engine)
        assert result.patched_content == fixed and not answers
        assert "+<button>Pay</button>" in result.unified_diff

    answers[:] = [short, short]
    with pytest.raises(Exception, match="only a part"):
        await build_source_diff(request, engine)
    answers[:] = [json.dumps({"patched_content": source})]
    with pytest.raises(ValueError, match="nothing to change in pay.tsx"):
        await build_source_diff(request, engine)


@pytest.mark.asyncio
async def test_voice_limit_stops_more_calls():
    """The voice model has a limit for each day. After it, the audit was silent and each step called Gemini twice."""
    from types import SimpleNamespace as NS

    from google.genai.errors import ClientError

    from app.models import PersonaId

    calls: list[str] = []
    wait = "7035s"

    class Models:
        async def generate_content(self, **kwargs):
            calls.append(kwargs["contents"])
            raise ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [{"retryDelay": wait}]}})

    engine = DirectGeminiEngine(api_key="test_key")
    engine._client = NS(aio=NS(models=Models()))  # type: ignore[assignment]
    for text in ("One.", "Two."):
        assert await engine.synthesize_speech(persona=PersonaId.COLOR_BLIND, text=text) is None
    assert len(calls) == 1

    wait = "1s"  # a short limit is only retried
    engine._speech_paused_until = 0.0
    assert await engine.synthesize_speech(persona=PersonaId.COLOR_BLIND, text="Three.") is None
    assert len(calls) == 3 and engine._speech_paused_until == 0.0


def test_page_that_does_not_open_gives_a_plain_message():
    from app.drivers.target_url import PageLoadError
    from app.run_helpers import describe_load_error

    raw = RuntimeError("Page.goto: net::ERR_CERT_DATE_INVALID at https://x.test/\nCall log:\n  - navigating to \"https://x.test/\"")
    message = describe_load_error(raw)
    assert "did not open (ERR_CERT_DATE_INVALID)" in message and "Call log" not in message and "goto" not in message
    assert "too long" in describe_load_error(TimeoutError())
    own = PageLoadError("Could not resolve target hostname (ERR_NAME_NOT_RESOLVED).")
    assert describe_load_error(own) == describe_run_error(own) == str(own)


def test_server_answers_hide_the_cause_and_the_content_of_a_request():
    from app.models import PreviewRequestPayload
    from app.run_helpers import describe_bad_request, service_error

    failed = service_error("The pull request", RuntimeError("401 for token ghp_secret123"))
    assert failed.status_code == 500 and "ghp_secret123" not in failed.detail and "The pull request" in failed.detail
    assert service_error("The voice", RuntimeError("429 RESOURCE_EXHAUSTED {'error': 1}")).status_code == 503

    with pytest.raises(ValueError) as caught:
        PreviewRequestPayload.model_validate({"target_url": "https://x.test", "persona": "hunter2"})
    message = describe_bad_request(caught.value)
    assert "persona" in message and "hunter2" not in message
