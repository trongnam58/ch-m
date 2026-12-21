"""Local-only inference client. Never import PyTorch in the benchmark interpreter."""

import hashlib
import json
import os
import subprocess
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

HOME = Path(__file__).resolve().parent
SPEC = json.loads((HOME / "model.json").read_bytes())
DEFAULT_MODEL = (
    Path.home()
    / ".cache/huggingface/hub/models--sail--Sailor2-1B-Chat/snapshots"
    / SPEC["revision"]
)
DEFAULT_PYTHON = HOME.parent / "scratch/bp81-inference/Scripts/python.exe"


class ModelError(RuntimeError):
    pass


def verify_model(path):
    for name, digest in SPEC["sha256"].items():
        try:
            with (path / name).open("rb") as f:
                ok = hashlib.file_digest(f, "sha256").hexdigest() == digest
        except OSError:
            ok = False
        if not ok:
            raise ModelError("Model missing or changed: " + name)


class Local:
    """One serial, lazy worker per command. No dialogue memory across calls."""

    def __init__(self, python=DEFAULT_PYTHON, path=DEFAULT_MODEL, timeout=120):
        self.python = Path(python)
        self.path = Path(path)
        self.timeout = timeout
        self.process = None
        self.failed = False
        self.audit = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        p, self.process = self.process, None
        if p is not None:
            p.stdin.close()
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stdout.close()

    def _start(self):
        if not self.python.is_file():
            raise ModelError("Inference interpreter missing")
        verify_model(self.path)
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in (
                "PATH",
                "USERPROFILE",
                "TEMP",
                "TMP",
                "SYSTEMROOT",
                "WINDIR",
                "APPDATA",
                "LOCALAPPDATA",
                "PROGRAMDATA",
                "SYSTEMDRIVE",
                "NUMBER_OF_PROCESSORS",
                "COMSPEC",
            )
        }
        env.update(
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            TOKENIZERS_PARALLELISM="false",
            OMP_NUM_THREADS="4",
        )
        self.process = subprocess.Popen(
            [
                str(self.python.resolve()),
                "-I",
                "-B",
                "-X",
                "utf8",
                str(HOME / "worker.py"),
                str(self.path.resolve()),
            ],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self._receive("ready")

    def _receive(self, field):
        q = Queue(maxsize=1)
        stream = self.process.stdout

        def read():
            try:
                q.put(stream.readline(65537))
            except (OSError, ValueError):
                q.put(b"")

        Thread(target=read, daemon=True).start()
        try:
            raw = q.get(timeout=self.timeout)
            packet = json.loads(raw)
        except (Empty, ValueError) as exc:
            raise ModelError("Local inference timed out or stopped") from exc
        if type(packet) is not dict or field not in packet or packet.get("error"):
            raise ModelError("Local inference failed")
        return packet

    def _call(self, kind, prompt, options):
        if self.failed:
            raise ModelError("Model unavailable")
        try:
            if self.process is None:
                self._start()
            msg = {"kind": kind, "prompt": prompt, "options": options}
            self.process.stdin.write(
                (json.dumps(msg, ensure_ascii=False) + "\n").encode()
            )
            self.process.stdin.flush()
            result = self._receive("answer")
            value = result["answer"]
            if (
                type(value) is not str
                or not value.strip()
                or (options and value not in options)
            ):
                raise ModelError("Invalid model output")
            self.audit.append(
                {
                    "job": kind,
                    "tokens_in": result["tokens_in"],
                    "tokens_out": result["tokens_out"],
                    "model_steps": result["steps"],
                }
            )
            return value
        except (OSError, KeyError, ValueError, ModelError) as exc:
            self.failed = True
            self.close()
            raise ModelError("Local runtime unavailable") from exc

    def choose(self, kind, prompt, options):
        if not options:
            raise ValueError("No choices")
        return self._call(kind, prompt, list(options))
