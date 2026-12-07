# AGENTS.md

This file provides guidance to coding agents working in this repository. `CLAUDE.md` is a symbolic link to it.

## Project

`ops-skills` is a Claude Code **plugin** with skills for platform and operations work: delivery pipelines,
observability, environments and resilience. The product is skill content (Markdown instructions plus bundled
references and scripts), not an application: there is no build step. The plugin is currently empty: it ships the
manifest, the declaration and the conformance checks, and no skills yet.

## Layout

- `.claude-plugin/plugin.json`: plugin manifest. Its version is the plugin's release version.
- `filierai.yml`: the plugin's declaration (contract, principles and taxonomy versions, declared skills). Keep
  it valid against the shared checks.
- `PRINCIPLES.md`: generated copy of the shared principles. Never edit it by hand; regenerate it with
  `filierai-hub generate principles --out PRINCIPLES.md` from the same hub tag the CI uses.
- `skills/<skill-name>/SKILL.md`: one directory per skill, when skills are added. The frontmatter `name` must
  match the directory name; `description` states when to use the skill.
- `.github/workflows/conformance.yml`: runs the shared conformance checks on every push and pull request.

## Rules

- The plugin works on its own: it does not depend on, or name, any tool that consumes its output. Documents in
  this repository use only the names `filierai-hub` and `filierai.yml` from that family.
- This repository is public and in English. No client names, local paths, internal identifiers or working notes.
- No attribution to AI tools or models in commits, pull requests, comments or documents.
- Pin the hub in CI to an explicit tag; move the pin only when a new tag is published.

## Checks

```sh
pipx run --spec git+https://github.com/MrBogomips/filierai-hub@v0.1.0-rc.1 filierai-hub check plugin --root .
```

Exit code 0 passes, 1 fails, 2 is a usage error.

## Git

Work on `feature/<slug>` or `fix/<slug>` branches, branch from `main`, conventional commit messages, squash on merge.
