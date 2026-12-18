"""Pilot hash covers its own materials plus an externally pinned engine release."""

from hashlib import sha256
from zipfile import ZipFile

from src.loan_v3 import common as c
from v401 import release as engine

from .study import HOME

ENGINE = "f521b7407ece08bf5d298d734ee077a2783302480982f915df88163cdeaad41a"
LOCK = HOME / "lock.json"
ZIP = c.ROOT / "archive/bpic2017-pilot-BPIC401.zip"


def inputs():
    engine.check(ENGINE)
    files = {
        p
        for p in HOME.rglob("*")
        if p.suffix in (".py", ".html", ".json", ".md") and p != LOCK
    }
    if any(p.is_symlink() or not p.resolve().is_relative_to(HOME) for p in files):
        raise ValueError("Bad pilot path")
    return {
        "engine": ENGINE,
        "pilot": {
            p.relative_to(c.ROOT).as_posix(): engine.lf(p) for p in sorted(files)
        },
    }


def check(pin):
    if (
        not pin
        or LOCK.is_symlink()
        or engine.lf(LOCK) != pin
        or inputs() != c.read(LOCK)
    ):
        raise ValueError("Pilot integrity failure")
    return pin


def freeze():
    c.dump(LOCK, inputs())
    return check(engine.lf(LOCK))


def package(pin):
    check(pin)
    engine.package(ENGINE)
    with ZipFile(engine.ZIP) as z:
        files = {k: z.read(k) for k in z.namelist()}
    for key, expected in (c.read(LOCK)["pilot"] | {"pilot401/lock.json": pin}).items():
        data = (c.ROOT / key).read_bytes().replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != expected:
            raise ValueError("Changed source")
        files[key] = data
    raw = engine.old.old.old.old.pack(files)
    digest = sha256(raw).hexdigest()
    for dest, content in (
        (ZIP, raw),
        (ZIP.with_suffix(".zip.sha256"), f"{digest}  {ZIP.name}\n".encode()),
    ):
        if not dest.exists():
            with dest.open("xb") as out:
                out.write(content)
        elif dest.read_bytes() != content:
            raise FileExistsError("Different existing package")
    return {"sha256": digest, "files": len(files)}
