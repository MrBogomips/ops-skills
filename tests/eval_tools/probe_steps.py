"""Step-level helpers for probe_scope.py: detector scripts and lazily evaluated job outputs.

Dev-only eval tooling. A detector step is a repo script the step invokes as a command, fed the
changed paths on stdin; its `key=value` lines (stdout or $GITHUB_OUTPUT) are the step's outputs.
"""

import os
import re
import subprocess
import tempfile
from pathlib import Path

INTERPRETERS = {".py": ["python3"], ".sh": ["bash"], ".js": ["node"], ".mjs": ["node"]}
EVENT = "pull_request"
KEPT_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT")  # no tokens or keys for agent-written code


class Unknown(Exception):
    """An expression or construct the probe does not evaluate."""


INTERPRETER = r"(?:bash|sh|python3?|node)\s+"
COMMAND = re.compile(r"(?:(?:^|[|;&])\s*(?:" + INTERPRETER + r")?|\b" + INTERPRETER + r")(?:\./)?([\w./\-]+)")


def find_script(run, repo):
    """The repo script a step invokes as a command; one named in a comment or argument is not."""
    for line in run.splitlines():
        code = re.sub(r"(?:^|\s)#.*", "", line).strip()
        for candidate in COMMAND.findall(code):
            if "/" in candidate and (repo / candidate).is_file():
                return candidate
    return None


def parse_key_values(text):
    pairs = (line.split("=", 1) for line in text.splitlines() if "=" in line)
    return {k.strip(): v.strip() for k, v in pairs if re.fullmatch(r"[\w-]+", k.strip())}


def script_outputs(step, repo, paths):
    script = find_script(step.get("run", ""), repo)
    if not script:
        raise Unknown("step runs no repo script")
    command = INTERPRETERS.get(Path(script).suffix, []) + [script]
    with tempfile.NamedTemporaryFile("r", suffix=".out") as out_file:
        env = {k: os.environ[k] for k in KEPT_ENV if k in os.environ}
        env.update(GITHUB_OUTPUT=out_file.name, GITHUB_EVENT_NAME=EVENT)
        result = subprocess.run(command, cwd=repo, input="\n".join(paths) + "\n",
                                capture_output=True, text=True, timeout=60, env=env)
        if result.returncode != 0:
            raise Unknown(f"{script} exited {result.returncode}: {result.stderr.strip()}")
        return {**parse_key_values(result.stdout), **parse_key_values(out_file.read())}


class LazyOutputs:
    """Job outputs evaluated one key at a time, so an unevaluable output spoils only itself."""

    def __init__(self, exprs, resolve):
        self.exprs, self.resolve, self.values = exprs, resolve, {}

    def get(self, key, default=""):
        if key not in self.exprs:
            return default
        if key not in self.values:
            self.values[key] = str(self.resolve(self.exprs[key]))
        return self.values[key]
