"""Publish complete runs using a sibling temporary directory."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep


def _unused(target):
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Use a new output directory: {target}")


@contextmanager
def fresh(target):
    """Retry transient Windows sharing locks without replacing an existing run."""
    target = Path(target)
    _unused(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent, prefix=".workflow-") as temp:
        draft = Path(temp)
        yield draft
        # OneDrive may still hold a child handle just after the last file closes.
        for delay in (0, 0.1, 0.25, 0.5, 1, 2, 3):
            if delay:
                sleep(delay)
            _unused(target)
            try:
                draft.rename(target)
                return
            except PermissionError as error:
                if getattr(error, "winerror", None) not in (5, 32, 33) or delay == 3:
                    raise
