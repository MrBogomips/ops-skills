---
max_turns: 60
timeout_seconds: 1800
allowed_tools: [Read, Write, Edit, Glob, Grep, Skill, Bash]
tags: [delivery]
---
Set up CI on GitHub Actions for this monorepo. Pull requests target `main`, and branch protection will require exactly one status check, so give me one check to require. On merge to `main`, publish the api and web images to GHCR. Put the entry workflow at `.github/workflows/ci.yml`. You cannot ask me questions.
