#!/usr/bin/env python3
"""Migrates a `cicd-pipelines` tailoring file to the `delivery` tailoring file.

Reads the bullet keys of the old file (`- Security policy: enforce`) and writes the same values as the YAML front
matter of the new file, followed by the old file's prose sections. A bullet value wrapped on indented lines is read
whole. A key the skill does not know is kept, under its label in snake case. Keys with a placeholder value are left
out. The old file is kept; an existing new file is never overwritten.

Exit status: 0 migrated, 1 nothing migrated (no source, or the target exists). Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import trace_event

SOURCE = ".eng-skills/cicd-pipelines.md"
TARGET = ".ops-skills/delivery.md"
SCRIPT = "skills/delivery/scripts/migrate_tailoring.py"

SCALARS = {"Security policy": "security_policy", "Cost context": "cost_context", "Visibility": "visibility"}
LISTS = {"Required checks": "required_checks", "Platforms": "platforms"}
PLATFORMS = {"github actions": "github-actions", "gitlab ci": "gitlab-ci", "gitlab ci/cd": "gitlab-ci",
             "azure pipelines": "azure-pipelines", "azure devops": "azure-pipelines", "jenkins": "jenkins"}
BULLET = re.compile(r"^- ([A-Z][A-Za-z ]+):\s*(.*?)\s*$")


def is_placeholder(value: str) -> bool:
    return not value or (value.startswith("{") and value.endswith("}"))


def platform_id(name: str) -> str:
    key = name.strip().lower()
    return PLATFORMS.get(key, re.sub(r"[^a-z0-9]+", "-", key).strip("-"))


def snake_case(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", label.strip().lower()).strip("_")


def bullets(lines: list[str]) -> list[tuple[str, str]]:
    """(label, value) of each key bullet, with the indented lines that continue its value."""
    found: list[list[str]] = []
    for line in lines:
        match = BULLET.match(line)
        if match:
            found.append([match.group(1), match.group(2)])
        elif found and line[:1] in (" ", "\t") and line.strip():
            found[-1][1] = f"{found[-1][1]} {line.strip()}".strip()
        elif not line.strip():
            continue
        elif found:
            found.append(["", ""])  # a line of another kind ends the value before it
    return [(label, value) for label, value in found if label]


def parse(text: str) -> tuple[dict, str]:
    """Returns the keys found before the first section heading, and the prose from that heading on."""
    values: dict = {}
    lines = text.splitlines()
    body_start = next((i for i, line in enumerate(lines) if line.startswith("## ")), len(lines))
    for label, value in bullets(lines[:body_start]):
        if is_placeholder(value):
            continue
        if label in SCALARS:
            values[SCALARS[label]] = value
        elif label in LISTS:
            items = [v.strip() for v in value.split(",") if v.strip()]
            values[LISTS[label]] = [platform_id(v) for v in items] if label == "Platforms" else items
        else:  # unknown to this skill: kept, never dropped, never over a known key
            key = snake_case(label)
            while key in values or key in SCALARS.values() or key in LISTS.values():
                key += "_"
            values[key] = value
    return values, "\n".join(lines[body_start:]).strip()


def render(values: dict, body: str) -> str:
    out = ["---"]
    for key, value in values.items():
        rendered = "[" + ", ".join(json.dumps(v) for v in value) + "]" if isinstance(value, list) else json.dumps(value)
        out.append(f"{key}: {rendered}")
    out += ["---", "", "# delivery", "", "Migrated from the cicd-pipelines tailoring file."]
    if body:
        out += ["", body]
    return "\n".join(out) + "\n"


def _main(argv: list[str] | None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--from", dest="source", default=SOURCE, help=f"old file (default {SOURCE})")
    parser.add_argument("--to", dest="target", default=TARGET, help=f"new file (default {TARGET})")
    args = parser.parse_args(argv)
    source, target = Path(args.source), Path(args.target)
    if not source.is_file():
        print(f"not migrated: no file at {args.source}")
        return 1
    if target.exists():
        print(f"not migrated: {args.target} already exists; compare the two by hand")
        return 1
    values, body = parse(source.read_text(encoding="utf-8"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(values, body), encoding="utf-8")
    print(f"migrated {args.source} to {args.target}: {', '.join(values) or 'no keys'}; the old file is kept")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Exit 1 (nothing migrated: no source, or the target exists) is recorded as not run."""
    return trace_event.run(SCRIPT, lambda _trace: _main(argv), lambda code: "ok" if code == 0 else "not_run")


if __name__ == "__main__":
    sys.exit(main())
