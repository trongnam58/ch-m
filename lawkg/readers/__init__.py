"""From a file of the EU Publications Office to a law graph. One reader for each format, one shape out.

The edition is read from the file itself. A file nobody has pinned is refused: its hash has to be in
sources.json or be given by the person who imports it, so that another file never slips in unnoticed.
"""

import hashlib
import json
import zipfile
from pathlib import Path

from .. import document
from . import formex, oj_pdf, xhtml

KNOWN = Path(__file__).with_name("sources.json")
LARGEST = 60_000_000


class Unsupported(ValueError):
    """The file is of a kind or a layout no reader here understands."""


def media(data: bytes) -> str:
    """By content, not by the name of the file."""
    head = data[:4000].lstrip(b"\xef\xbb\xbf \r\n\t")
    if data[:4] == b"PK\x03\x04":
        return "formex"
    if head[:4] == b"%PDF":
        return "pdf"
    if b"<html" in head.lower():
        return "xhtml"
    if head[:5] == b"<?xml" and any(t in head for t in (b"<ACT", b"<CONS.ACT")):
        return "formex"
    raise Unsupported(
        "Chỉ đọc được FORMEX (zip hoặc XML), XHTML của Văn phòng Xuất bản EU và PDF của Công báo EU."
    )


# What the libraries raise on a damaged file, and on one that lacks a part every such file has.
BROKEN = (zipfile.BadZipFile, SyntaxError, RuntimeError, AttributeError, KeyError)
READERS = {"formex": formex.read, "xhtml": xhtml.read, "pdf": oj_pdf.read}


def known() -> dict[str, dict]:
    return json.loads(KNOWN.read_text(encoding="utf-8"))


def load(data: bytes, sha256: str | None = None) -> dict:
    """The law graph of one file. `sha256`: the hash the importer vouches for, when it is not a known file."""
    if len(data) > LARGEST:
        raise Unsupported("Tệp quá lớn.")
    kind, digest = media(data), hashlib.sha256(data).hexdigest()
    try:
        celex, edition, language, blocks = READERS[kind](data)
    except BROKEN as error:
        raise Unsupported(f"Tệp {kind} hỏng hoặc thiếu phần cần có: {type(error).__name__}.") from error
    about = document.Edition(celex, edition, language, kind, digest)
    listed = known().get(digest)
    if listed and (listed["celex"], listed["edition"], listed["language"]) != (celex, edition, language):
        raise Unsupported(f"Tệp ghi {about.name}, khác với danh mục nguồn đã biết: {listed}.")
    if not listed and sha256 != digest:
        raise Unsupported(
            f"Tệp chưa có trong danh mục nguồn. Tệp tự ghi là {about.name}. Đối chiếu với nơi phát hành, "
            f"rồi thêm --sha256 {digest}"
        )
    made = document.build(about, blocks)
    return made | {"document": made["document"] | {"pinned": "danh mục" if listed else "người nhập"}}
