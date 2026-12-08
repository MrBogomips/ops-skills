# AGENTS.md

This file provides guidance to coding agents working in this repository. `CLAUDE.md` is a symbolic link to it.

## Project

`ops-skills` is a Claude Code **plugin** with skills for platform and operations work: delivery pipelines,
observability, environments and resilience. The product is skill content (Markdown instructions plus bundled
references and scripts), not an application: there is no build step. It ships the `delivery` skill and its
reviewer agent; observability, environments and resilience follow.

## Layout

- `.claude-plugin/plugin.json`: plugin manifest. Its version is the plugin's release version.
- `filierai.yml`: the plugin's declaration (contract, principles and taxonomy versions, declared skills). Keep
  it valid against the shared checks.
- `PRINCIPLES.md`: generated copy of the shared principles. Never edit it by hand; regenerate it with
  `filierai-hub generate principles --out PRINCIPLES.md` from the same hub tag the CI uses.
- `skills/<skill-name>/SKILL.md`: one directory per skill. The frontmatter `name` must match the directory name;
  `description` states when to use the skill. `references/`, `scripts/` and `assets/` hold what the skill loads on
  demand; the contract fixes `references/rules.md` (rule catalog) and `references/checks.md` (executable checks).
- `agents/<agent-name>.md`: read-only reviewers shipped with the plugin.
- `tests/`: unit tests for bundled scripts (standard-library `unittest`; the gate checks need PyYAML).
- `evals/`: eval cases for `claude plugin eval`.
- `.github/workflows/tests.yml`: runs the unit tests on every push and pull request.
- `.github/workflows/conformance.yml`: runs the shared conformance checks on every push and pull request.

Skills are methodological: each project tailors them in one file per skill, `.ops-skills/<skill-name>.md` at the
project's root, created by the skill on first use, with the values scripts read in a YAML front matter.

## Rules

- The plugin works on its own: it does not depend on, or name, any tool that consumes its output. Documents in
  this repository use only the names `filierai-hub` and `filierai.yml` from that family.
- This repository is public and in English. No client names, local paths, internal identifiers or working notes.
- No attribution to AI tools or models in commits, pull requests, comments or documents.
- Pin the hub in CI to an explicit tag; move the pin only when a new tag is published.

## Checks

```sh
python3 -m unittest discover tests        # unit tests for bundled scripts
claude plugin validate .                   # manifest, skills and agents
claude plugin eval . --scaffold --allow-tools Bash Write Edit --no-publish --trust-plugin --runs 1
```

Conformance:

```sh
pipx run --spec git+https://github.com/MrBogomips/filierai-hub@v0.2.0 filierai-hub check plugin --root .
```

Exit code 0 passes, 1 fails, 2 is a usage error.

## Git

Work on `feature/<slug>` or `fix/<slug>` branches, branch from `main`, conventional commit messages, squash on merge.
