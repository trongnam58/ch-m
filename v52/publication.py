"""Publish only complete results. OneDrive may temporarily hold a new directory open."""

import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


def unused(target):
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)


@contextmanager
def publish(target):
    unused(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent, prefix=".v52-") as temp:
        work = Path(temp) / "run"
        work.mkdir()
        yield work
        # A transient sharing violation must not re-run the experiment or overwrite a competing output.
        for delay in (0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 2.0, 3.0, None):
            unused(target)
            try:
                work.rename(target)
            except PermissionError:
                unused(target)
                if delay is None:
                    raise
                time.sleep(delay)
            else:
                return
