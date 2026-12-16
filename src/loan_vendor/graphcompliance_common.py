"""Small validation helpers; no provider imports or implicit network access."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any

JSONLLM = Callable[[str, str], dict[str, Any] | str]


def require_text(value: Any, field: str, *, empty: bool = False) -> str:
    if not isinstance(value, str) or (not empty and not value.strip()):
        raise ValueError(f"{field} must be {'a' if empty else 'a nonempty'} string")
    return value


def require_list(value: Any, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    return value


def string_list(value: Any, field: str) -> list[str]:
    return [require_text(item, field).strip() for item in require_list(value, field)]


def probability(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number between 0 and 1")
    result = float(value)
    if not math.isfinite(result) or not 0 <= result <= 1:
        raise ValueError(f"{field} must be a number between 0 and 1")
    return result


def checked_span(value: Any, text: str, field: str, quote: str | None = None) -> list[int] | None:
    if value is None:
        if quote is not None and quote not in text:
            raise ValueError(f"{field} quote is not in the source text")
        return None
    if (
        not isinstance(value, list)
        or len(value) != 2
        or any(type(part) is not int for part in value)
        or not 0 <= value[0] < value[1] <= len(text)
    ):
        raise ValueError(f"{field} must be a valid half-open character span")
    if quote is not None and text[value[0]:value[1]] != quote:
        raise ValueError(f"{field} quote does not match its source span")
    return list(value)


def call_json(llm: JSONLLM, system: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Call the supplied function exactly once and require a JSON object.

    Provider failures propagate. Invalid responses are errors, not empty graphs.
    Both inputs and outputs are copied through JSON to avoid shared mutable state.
    """
    if not callable(llm):
        raise TypeError("llm must be a callable accepting (system, user)")
    response = llm(system, json.dumps(payload, ensure_ascii=False, allow_nan=False))
    try:
        obj = json.loads(response) if isinstance(response, str) else response
        obj = json.loads(json.dumps(obj, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError("LLM response must be valid JSON") from error
    if not isinstance(obj, dict):
        raise ValueError("LLM response must be a JSON object")
    return obj
