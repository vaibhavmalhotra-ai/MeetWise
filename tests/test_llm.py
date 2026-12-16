import json
from types import SimpleNamespace

import pytest

from meetwise.config import Settings
from meetwise.llm.client import (
    AnthropicLLM,
    BudgetExceeded,
    CachedLLM,
    CostTracker,
    LLMError,
    LLMResult,
    MockLLM,
    ScriptedLLM,
    make_llm,
)
from meetwise.llm.pricing import cost_usd


def test_haiku_pricing_and_long_prompt_tier():
    assert cost_usd("claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)
    assert cost_usd("claude-haiku-5-5", 0, 1_000_000) == pytest.approx(0.50)
    # Over 100k input tokens the whole call is billed at the higher rate.
    assert cost_usd("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)
    with pytest.raises(KeyError):
        cost_usd("claude-typo", 1, 1)


def test_tracker_logs_calls_and_enforces_budget(tmp_path):
    log = tmp_path / "calls.jsonl"
    tr = CostTracker(max_cost_usd=0.01, log_path=log)
    tr.record(LLMResult("{}", "claude-haiku-5-5", 50_000, 1_000, 1.5), query_id="q1")
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert rows[0]["query_id"] == "q1"
    assert rows[0]["cost_usd"] == pytest.approx(0.0055)
    assert tr.summary()["calls"] == 1
    # 0.0055 spent; a further worst case of 50k chars + 16k output tokens would pass $0.01.
    with pytest.raises(BudgetExceeded):
        tr.check_budget("claude-haiku-5-5", 50_000, 16_000)


def test_cache_serves_repeat_calls_for_free(tmp_path):
    inner = ScriptedLLM(['{"a": 1}'], model="claude-haiku-5-5")
    llm = CachedLLM(inner, tmp_path)
    first = llm.complete("sys", "prompt", {})
    second = llm.complete("sys", "prompt", {})  # ScriptedLLM would raise if called again
    assert first.text == second.text and second.cached and not first.cached
    tr = CostTracker()
    assert tr.record(second)["cost_usd"] == 0.0


def _fake_client(text, stop_reason="end_turn"):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=300),
            stop_reason=stop_reason,
            _request_id="req_123",
        )

    return SimpleNamespace(messages=SimpleNamespace(create=create)), calls


def test_anthropic_client_request_and_usage():
    client, calls = _fake_client('{"ok": true}')
    llm = AnthropicLLM(client=client)
    schema = {"type": "object"}
    res = llm.complete("system text", "user text", schema)
    req = calls[0]
    assert req["model"] == "claude-haiku-5-5"
    assert req["system"] == "system text"
    assert req["output_config"] == {"effort": "medium",
                                    "format": {"type": "json_schema", "schema": schema}}
    assert "temperature" not in req and "thinking" not in req
    assert res.text == '{"ok": true}'
    assert (res.input_tokens, res.output_tokens, res.request_id) == (1200, 300, "req_123")


def test_anthropic_refusal_and_truncation():
    client, _ = _fake_client("", stop_reason="refusal")
    with pytest.raises(LLMError, match="declined"):
        AnthropicLLM(client=client).complete("s", "p", {})
    client, _ = _fake_client('{"partial', stop_reason="max_tokens")
    assert AnthropicLLM(client=client).complete("s", "p", {}).text == ""


def test_make_llm_falls_back_to_mock_without_credentials(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))  # no `ant` profile here
    with pytest.warns(UserWarning, match="MockLLM"):
        llm = make_llm(Settings(llm_cache_dir=None))
    assert isinstance(llm, MockLLM)
    assert isinstance(make_llm(Settings(llm_provider="mock")), MockLLM)
    with pytest.raises(ValueError):
        make_llm(Settings(llm_provider="openai"))


def test_settings_default_model(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert Settings.from_env(env_file=None).llm_model == "claude-haiku-5-5"
