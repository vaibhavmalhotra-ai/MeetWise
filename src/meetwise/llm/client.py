"""LLM clients with token/cost logging, a response cache and a spend cap.

- `AnthropicLLM`: Claude via the official SDK, JSON constrained by a JSON schema.
- `MockLLM`: offline, deterministic heuristic answers (runs everything without an API key).
- `ScriptedLLM`: returns fixed texts in order (for tests).
- `CachedLLM`: wraps any client; identical requests are served from disk (reproducible evals).
- `CostTracker`: appends one JSON line per call and stops a run that exceeds its budget.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import time
import warnings
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from meetwise.config import Settings, has_anthropic_credentials
from meetwise.llm.pricing import cost_usd, estimate_tokens


class LLMError(RuntimeError):
    """A call failed (API error, refusal, truncated output). Message is user-facing."""


class BudgetExceeded(LLMError):
    """The run would go over MAX_RUN_COST_USD."""


@dataclass
class LLMResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    stop_reason: str | None = None
    request_id: str | None = None
    cached: bool = False

    @property
    def cost_usd(self) -> float:
        return cost_usd(self.model, self.input_tokens, self.output_tokens)


class LLM(Protocol):
    model: str

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMResult: ...


# --------------------------------------------------------------------------- Anthropic


class AnthropicLLM:
    """Claude Messages API with structured JSON output (`output_config.format`)."""

    def __init__(
        self,
        model: str = "claude-haiku-5-5",
        effort: str = "medium",
        max_tokens: int = 16000,
        client: Any | None = None,
    ) -> None:
        if client is None:
            import anthropic  # imported lazily so tests and mock runs never need credentials

            client = anthropic.Anthropic()
        self._client = client
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMResult:
        import anthropic

        t0 = time.perf_counter()
        try:
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": self.effort,
                    "format": {"type": "json_schema", "schema": schema},
                },
            )
        except anthropic.AuthenticationError as e:
            raise LLMError(
                "Anthropic rejected the credentials. Check ANTHROPIC_API_KEY in .env "
                "or run `ant auth login`."
            ) from e
        except anthropic.RateLimitError as e:
            raise LLMError("Rate limited by the Anthropic API after retries; try later.") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Anthropic API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMError("Could not reach the Anthropic API (network error).") from e
        latency = time.perf_counter() - t0

        usage = resp.usage
        result = LLMResult(
            text="".join(b.text for b in resp.content if getattr(b, "type", None) == "text"),
            model=self.model,
            input_tokens=int(usage.input_tokens),
            output_tokens=int(usage.output_tokens),
            latency_s=latency,
            stop_reason=resp.stop_reason,
            request_id=getattr(resp, "_request_id", None),
        )
        if resp.stop_reason == "refusal":
            raise LLMError("The model declined this request (stop_reason=refusal).")
        if resp.stop_reason == "max_tokens":
            # Still returned so the caller can log the spend before retrying or failing.
            result.text = ""
        return result


# --------------------------------------------------------------------------- Mock / scripted

_PROMPT_TURN = re.compile(r"^\[(t\d+)\] ([^:\n]+): (.*)$", re.MULTILINE)
_QUERY = re.compile(r"^QUERY: (.*)$", re.MULTILINE)
_DECISION = re.compile(r"\b(we (?:decided|agreed)|let's go with|agreed|decision|decide)\b", re.IGNORECASE)
_TENTATIVE = re.compile(r"\b(maybe|could|might|should|perhaps|probably)\b", re.IGNORECASE)
_COMMIT = re.compile(r"\b(i'll|i will|i'm going to|i am going to)\b", re.IGNORECASE)
_DATE = re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|today|"
    r"next week|next meeting|end of (?:the )?(?:day|week|month))\b",
    re.IGNORECASE,
)
_WORD = re.compile(r"[a-z0-9']+")


def _first_sentence(text: str, max_words: int = 30) -> str:
    sent = re.split(r"(?<=[.!?])\s+", text.strip())[0]
    words = sent.split()
    return " ".join(words[:max_words])


class MockLLM:
    """Offline stand-in for Claude. Reads the transcript lines from the prompt and builds a
    schema-valid answer with simple keyword rules. Its quality numbers mean nothing; it exists
    so the pipeline, logging and evaluation can run end-to-end without an API key."""

    model = "mock"

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMResult:
        turns = _PROMPT_TURN.findall(prompt)
        q = _QUERY.search(prompt)
        qwords = set(_WORD.findall(q.group(1).lower())) if q else set()

        def score(t: tuple[str, str, str]) -> tuple[int, int]:
            words = set(_WORD.findall(t[2].lower()))
            return (len(words & qwords), len(t[2]))

        ranked = sorted(turns, key=score, reverse=True)[:4]
        ranked.sort(key=lambda t: int(t[0][1:]))
        summary = [{"text": _first_sentence(t[2]), "turn_ids": [t[0]]} for t in ranked]
        decisions = [
            {
                "text": _first_sentence(t[2]),
                "status": "tentative_agreement" if _TENTATIVE.search(t[2]) else "confirmed_decision",
                "turn_ids": [t[0]],
            }
            for t in turns
            if _DECISION.search(t[2])
        ][:3]
        actions = []
        for tid, speaker, text in turns:
            if _COMMIT.search(text):
                date = _DATE.search(text)
                actions.append(
                    {
                        "description": _first_sentence(text, 20),
                        "owner": speaker,
                        "due_date": date.group(1) if date else None,
                        "turn_ids": [tid],
                    }
                )
        out = {"summary": summary, "decisions": decisions, "action_items": actions[:3]}
        text = json.dumps(out)
        return LLMResult(
            text=text,
            model=self.model,
            input_tokens=estimate_tokens(system + prompt),
            output_tokens=estimate_tokens(text),
            latency_s=0.0,
            stop_reason="end_turn",
        )


class ScriptedLLM:
    """Returns the given texts in order; records every prompt it receives."""

    def __init__(self, texts: list[str], model: str = "mock") -> None:
        self._texts = list(texts)
        self.model = model
        self.prompts: list[str] = []

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMResult:
        self.prompts.append(prompt)
        if not self._texts:
            raise LLMError("ScriptedLLM has no responses left")
        text = self._texts.pop(0)
        return LLMResult(text, self.model, estimate_tokens(prompt), estimate_tokens(text), 0.0,
                         "end_turn")


# --------------------------------------------------------------------------- cache


class CachedLLM:
    """Disk cache keyed by (model, settings, system, prompt, schema). Cached calls cost $0."""

    def __init__(self, inner: LLM, cache_dir: pathlib.Path, salt: str = "") -> None:
        self.inner = inner
        self.model = inner.model
        self.cache_dir = cache_dir
        self.salt = salt or f"effort={getattr(inner, 'effort', '')}"

    def _key(self, system: str, prompt: str, schema: dict[str, Any]) -> str:
        blob = json.dumps([self.model, self.salt, system, prompt, schema], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMResult:
        path = self.cache_dir / f"{self._key(system, prompt, schema)}.json"
        if path.exists():
            data = json.loads(path.read_text())
            return LLMResult(**{**data, "cached": True})
        result = self.inner.complete(system, prompt, schema)
        if result.text and result.stop_reason not in ("refusal", "max_tokens"):
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({**asdict(result), "cached": False}))
        return result


# --------------------------------------------------------------------------- cost tracking


@dataclass
class CostTracker:
    """Logs every call (tokens, USD, latency) and enforces a per-run spend cap."""

    max_cost_usd: float = 5.0
    log_path: pathlib.Path | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total_cost_usd(self) -> float:
        return sum(c["cost_usd"] for c in self.calls)

    def check_budget(self, model: str, prompt_chars: int, max_output_tokens: int) -> None:
        """Refuse a call whose worst-case cost would push the run over budget."""
        worst = cost_usd(model, prompt_chars // 4, max_output_tokens)
        if self.total_cost_usd + worst > self.max_cost_usd:
            raise BudgetExceeded(
                f"Run budget ${self.max_cost_usd:.2f} would be exceeded "
                f"(spent ${self.total_cost_usd:.4f}, next call up to ${worst:.4f}). "
                "Raise MAX_RUN_COST_USD in .env to continue."
            )

    def record(self, result: LLMResult, **context: Any) -> dict[str, Any]:
        row = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "model": result.model,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cost_usd": 0.0 if result.cached else round(result.cost_usd, 8),
            "uncached_cost_usd": round(result.cost_usd, 8),
            "latency_s": round(result.latency_s, 3),
            "cached": result.cached,
            "stop_reason": result.stop_reason,
            "request_id": result.request_id,
            **context,
        }
        self.calls.append(row)
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        return row

    def summary(self) -> dict[str, Any]:
        n = len(self.calls)
        live = [c for c in self.calls if not c["cached"]]
        return {
            "calls": n,
            "cached_calls": n - len(live),
            "input_tokens": sum(c["input_tokens"] for c in self.calls),
            "output_tokens": sum(c["output_tokens"] for c in self.calls),
            "cost_usd": round(self.total_cost_usd, 6),
            "uncached_cost_usd": round(sum(c["uncached_cost_usd"] for c in self.calls), 6),
            "mean_latency_s": round(sum(c["latency_s"] for c in live) / len(live), 3)
            if live
            else 0.0,
        }


# --------------------------------------------------------------------------- factory


def make_llm(settings: Settings, force_mock: bool = False) -> LLM:
    """Build the configured client. Falls back to MockLLM (with a warning) if no credentials."""
    if force_mock or settings.llm_provider == "mock":
        inner: LLM = MockLLM()
    elif settings.llm_provider == "anthropic":
        if not has_anthropic_credentials():
            warnings.warn(
                "No Anthropic credentials found (ANTHROPIC_API_KEY or `ant auth login`); "
                "using the offline MockLLM. Results are NOT model results.",
                stacklevel=2,
            )
            inner = MockLLM()
        else:
            inner = AnthropicLLM(settings.llm_model, settings.llm_effort, settings.llm_max_tokens)
    else:
        raise ValueError(f"Unknown LLM_PROVIDER {settings.llm_provider!r} (use anthropic or mock)")
    if settings.llm_cache_dir is not None and inner.model != "mock":
        return CachedLLM(inner, settings.llm_cache_dir)
    return inner
