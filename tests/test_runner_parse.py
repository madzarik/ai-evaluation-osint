import json

from fcr.backends import Raw
from fcr.backends.base import Backend
from fcr.backends.opencode import parse_events
from fcr.cache import Cache
from fcr.parse import parse_response
from fcr.runner import Job, execute


class Counting(Backend):
    name = "count"

    def __init__(self, responses):
        super().__init__("m")
        self.responses = list(responses)
        self.calls = 0

    async def generate(self, system, user, images=None):
        self.calls += 1
        return self.responses.pop(0)


GOOD = '{"verdict": "Refuted", "confidence": 80}'


async def test_cache_hit_avoids_second_call(tmp_path):
    cache = Cache(tmp_path / "c.sqlite")
    b = Counting([Raw(text=GOOD)])
    r1 = await execute([Job(b, "s", "u")], cache, {"count": 2})
    r2 = await execute([Job(b, "s", "u")], cache, {"count": 2})
    assert b.calls == 1 and not r1[0].cached and r2[0].cached and r2[0].raw.text == GOOD


async def test_salt_makes_distinct_calls(tmp_path):
    cache = Cache(tmp_path / "c.sqlite")
    b = Counting([Raw(text=GOOD), Raw(text=GOOD)])
    await execute([Job(b, "s", "u", salt="original"), Job(b, "s", "u", salt="rerun")], cache, {"count": 2})
    assert b.calls == 2


async def test_errors_not_cached_and_retryable_retried(tmp_path, monkeypatch):
    import fcr.runner as runner

    async def no_sleep(_):
        return None
    monkeypatch.setattr(runner.asyncio, "sleep", no_sleep)
    cache = Cache(tmp_path / "c.sqlite")
    b = Counting([Raw(error="429 rate limit", retryable=True), Raw(text=GOOD)])
    r = await execute([Job(b, "s", "u")], cache, {"count": 1})
    assert r[0].raw.text == GOOD and b.calls == 2
    b2 = Counting([Raw(error="403 subscription required")])
    r = await execute([Job(b2, "s", "u2")], cache, {"count": 1})
    assert r[0].raw.error and len(cache) == 1


async def test_breaker_stops_after_repeated_fatal_errors(tmp_path):
    cache = Cache(tmp_path / "c.sqlite")
    b = Counting([Raw(error="403 nope")] * 20)
    await execute([Job(b, "s", f"u{i}") for i in range(20)], cache, {"count": 1})
    assert b.calls == 5


def test_parse_fenced_and_think_and_prose():
    t = 'Sure!\n<think>{"verdict": "Supported"}</think>\n```json\n{"verdict": "refuted", "confidence": 0.7, ' \
        '"independent_source_ids": ["[ID: AB12]"], "independent_source_count": "3"}\n```'
    p = parse_response(t)
    assert p["verdict"] == "Refuted" and p["confidence"] == 70 and p["independent_source_count"] == 3
    assert p["independent_source_ids"] == ["AB12"]
    assert parse_response("no json here") is None
    assert parse_response('{"verdict": "maybe"}') is None
    assert parse_response('Answer: {"verdict": "Not enough evidence", "note": "a {brace} in string"}')["verdict"] \
        == "Not Enough Evidence"


def test_opencode_event_parsing():
    out = "\n".join(json.dumps(e) for e in [
        {"type": "step_start", "sessionID": "s1", "part": {"type": "step-start"}},
        {"type": "text", "sessionID": "s1", "part": {"type": "text", "text": GOOD}},
        {"type": "step_finish", "sessionID": "s1", "part": {"type": "step-finish", "tokens": {"input": 5}, "cost": 0.1}},
    ])
    r = parse_events(out)
    assert r.text == GOOD and r.error is None and r.meta["cost"] == 0.1
    err = json.dumps({"type": "error", "error": {"type": "provider.free-limit", "message": "Free usage limit reached",
                                                 "status": 429}})
    r = parse_events(err)
    assert r.error and r.retryable
    r = parse_events(json.dumps({"type": "error", "error": {"type": "provider.auth", "message": "subscription "
                                                            "required", "status": 403}}))
    assert r.error and not r.retryable


def test_opencode_empty_or_errored_output_is_retryable_error():
    r = parse_events(json.dumps({"type": "step_start", "sessionID": "s", "part": {"type": "step-start"}}))
    assert r.error and r.retryable
    partial = "\n".join(json.dumps(e) for e in [
        {"type": "text", "part": {"type": "text", "text": '{"verdict": "Ref'}},
        {"type": "error", "error": {"type": "x", "message": "stream reset", "status": 500}}])
    r = parse_events(partial)
    assert r.error and not r.text


async def test_backend_exception_becomes_error_not_crash(tmp_path):
    class Boom(Backend):
        name = "boom"

        async def generate(self, system, user, images=None):
            raise RuntimeError("server failed")
    r = await execute([Job(Boom("m"), "s", "u")], Cache(tmp_path / "c.sqlite"), {"boom": 1}, max_retries=0)
    assert "server failed" in r[0].raw.error


def test_duplicates_noted_string_false():
    assert parse_response('{"verdict": "Refuted", "duplicates_noted": "false"}')["duplicates_noted"] is False
    assert parse_response('{"verdict": "Refuted", "duplicates_noted": "yes"}')["duplicates_noted"] is True


def test_claude_bare_mode_in_cache_key(monkeypatch):
    from fcr.backends.cli import ClaudeBackend
    b = ClaudeBackend("m")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    k1 = Job(b, "s", "u").key()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert Job(b, "s", "u").key() != k1
