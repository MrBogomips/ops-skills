"""Shared helpers for the tests of skills/delivery/scripts.

The scripts import their siblings by bare name, and docs-impact also ships a ``report``
module, so a bare ``import report`` in a test would depend on which test ran first.
``load`` imports a module of the delivery scripts with ``report`` isolated.
"""

import importlib
import json
import os
import stat
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "delivery" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "cicd"


def load(name):
    """Import ``name`` from the delivery scripts, leaving other ``report`` modules alone."""
    saved = sys.modules.pop("report", None)
    sys.path.insert(0, str(SCRIPTS))
    try:
        return importlib.import_module(name)
    finally:
        sys.path.remove(str(SCRIPTS))
        sys.modules.pop("report", None)
        if saved is not None:
            sys.modules["report"] = saved


FAKE_GH = textwrap.dedent('''\
    #!{python}
    """Serve a recorded fixture folder the way gh would, and log each call."""
    import json, sys
    from pathlib import Path

    fixture = Path({fixture!r})
    args = sys.argv[1:]
    with open({log!r}, "a", encoding="utf-8") as log:
        log.write(json.dumps(args) + "\\n")
    if args[:2] == ["run", "list"]:
        name = "runs.json"
    elif args[:2] == ["run", "view"]:
        name = "jobs-%s.json" % args[2]
    elif args[:2] == ["pr", "list"]:
        name = "prs.json"
    elif args[:1] == ["api"] and "actions/caches" in args[2]:
        caches = fixture / "caches.json"
        entries = json.loads(caches.read_text(encoding="utf-8")) if caches.is_file() else []
        sys.stdout.write("".join(json.dumps(e) + "\\n" for e in entries))
        sys.exit(0)
    else:
        sys.exit("unexpected call")
    sys.stdout.write((fixture / name).read_text(encoding="utf-8"))
    ''')


def install_fake_gh(bin_dir: Path, fixture: Path) -> Path:
    """Put an executable ``gh`` serving ``fixture`` into ``bin_dir``; return its call log."""
    log = bin_dir / "calls.log"
    script = bin_dir / "gh"
    script.write_text(
        FAKE_GH.format(python=sys.executable, fixture=str(fixture), log=str(log)), encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return log


def read_calls(log: Path) -> list[list[str]]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def path_with(bin_dir: Path) -> str:
    return str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
