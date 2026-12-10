"""Execution traces: one event per run of a script, when the harness names a folder for them.

The folder is the environment variable ``HARNESS_TRACE_DIR``, an absolute path. When it is unset
or empty nothing is written and no file is created. Events are appended to ``<plugin>.jsonl`` in
that folder, one JSON object per line, LF-terminated, in a single write on a file opened for
appending. An event holds names, times and outcomes only. Writing a trace never changes what the
script does: any error while writing drops the event silently.

Standard library only.
"""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

VARIABLE = "HARNESS_TRACE_DIR"
SKILL = "delivery"
PLUGIN_ROOT = Path(__file__).resolve().parents[3]
MANIFEST = PLUGIN_ROOT / ".claude-plugin" / "plugin.json"
OUTCOMES = ("ok", "failed", "not_run")


def utc_stamp(epoch: float) -> str:
    """``YYYY-MM-DDThh:mm:ss.mmmZ`` in UTC."""
    moment = datetime.fromtimestamp(epoch, tz=timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def append_event(folder: str, plugin: str, event: dict) -> None:
    """Append one event to ``<folder>/<plugin>.jsonl`` in one binary write; never raises."""
    try:
        os.makedirs(folder, exist_ok=True)
        line = (json.dumps(event, ensure_ascii=False, separators=(", ", ": ")) + "\n").encode("utf-8")
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
        fd = os.open(os.path.join(folder, f"{plugin}.jsonl"), flags, 0o644)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except Exception:  # a trace that cannot be written is dropped
        pass


def manifest() -> tuple[str, str] | None:
    """The plugin's name and version, or None when the manifest cannot be read."""
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        return str(data["name"]), str(data["version"])
    except Exception:
        return None


class Trace:
    """The trace of one run of a script: its start, its phases and, at the end, its outcome."""

    def __init__(self, script: str) -> None:
        self.script = script
        self.outcome: str | None = None  # set by the script when the exit status is ambiguous
        self._epoch = time.time()
        self._clock = time.monotonic()
        self._phases: list[dict] = []

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        began = time.monotonic()
        try:
            yield
        finally:
            self._phases.append({"name": name, "duration_ms": int((time.monotonic() - began) * 1000)})

    def finish(self, outcome: str) -> None:
        folder = os.environ.get(VARIABLE, "")
        identity = manifest() if folder and os.path.isabs(folder) else None
        if not os.path.isabs(folder) or identity is None or outcome not in OUTCOMES:
            return
        plugin, version = identity
        event = {"plugin": plugin, "version": version, "skill": SKILL, "script": self.script,
                 "start": utc_stamp(self._epoch),
                 "duration_ms": int((time.monotonic() - self._clock) * 1000), "outcome": outcome}
        if self._phases:
            event["phases"] = self._phases
        append_event(folder, plugin, event)


def run(script: str, main: Callable[[Trace], int], outcome_of: Callable[[int], str]) -> int:
    """Run ``main`` and write its event: ``trace.outcome`` when set, else ``outcome_of(exit status)``.

    An argument error (``SystemExit``) is recorded as ``not_run``, a crash as ``failed``; both are
    re-raised unchanged.
    """
    trace = Trace(script)
    try:
        code = main(trace)
    except SystemExit:
        trace.finish(trace.outcome or "not_run")
        raise
    except BaseException:
        trace.finish("failed")
        raise
    trace.finish(trace.outcome or outcome_of(code))
    return code
