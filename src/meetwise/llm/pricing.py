"""Per-model token prices (USD per million tokens) for cost logging.

Source: Anthropic model pricing as of 2026-12 (claude-api reference). Check
https://platform.claude.com/docs/en/about-claude/pricing before quoting costs in the report.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    input_per_mtok: float
    output_per_mtok: float
    # Some models charge more once a prompt exceeds a threshold (Haiku 5.5: >100k tokens).
    long_threshold: int | None = None
    long_input_per_mtok: float | None = None
    long_output_per_mtok: float | None = None


PRICES: dict[str, Price] = {
    "claude-haiku-5-5": Price(0.10, 0.50, 100_000, 0.50, 2.50),
    "claude-sonnet-5-5": Price(2.00, 10.00),
    "claude-opus-5-5": Price(4.00, 20.00),
    "mock": Price(0.0, 0.0),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Cost of one call. Unknown models raise, so a typo never logs a silent $0."""
    try:
        p = PRICES[model]
    except KeyError as e:
        raise KeyError(f"No price for model {model!r}; add it to meetwise.llm.pricing") from e
    inp, out = p.input_per_mtok, p.output_per_mtok
    if p.long_threshold is not None and input_tokens > p.long_threshold:
        inp, out = p.long_input_per_mtok or inp, p.long_output_per_mtok or out
    return (input_tokens * inp + output_tokens * out) / 1_000_000


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 characters per token) for budget checks before a call."""
    return max(1, len(text) // 4)
