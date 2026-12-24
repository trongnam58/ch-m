"""Files a person wrote or may have edited: one that cannot be used is named, whatever is wrong with it."""

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")


class Broken(ValueError):
    """The command line shows this as it is and stops."""


def load(path: Path, check: Callable[[object], T]) -> T:
    """The JSON of this file as `check` makes it. A byte order mark, as Windows editors write, is fine."""
    try:
        return check(json.loads(path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        why = f"{type(error).__name__}: {error}"
        raise Broken(f"{path}: không đọc được, tệp hỏng hoặc sai cấu trúc ({why})") from None


def mapping(data: object) -> Mapping:
    if not isinstance(data, dict):
        raise TypeError("cần một đối tượng JSON {...}")
    return data


def entries(data: object, *needed: str) -> Mapping[str, Mapping]:
    """An object of objects, each with these keys."""
    for name, x in mapping(data).items():
        if gone := [k for k in needed if k not in mapping(x)]:
            raise ValueError(f"{name}: thiếu {', '.join(gone)}")
    return data
