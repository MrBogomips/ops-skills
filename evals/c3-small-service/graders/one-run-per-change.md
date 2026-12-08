---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
PASS only if one push to a pull request branch starts this workflow once: push triggers are limited to main (or tags) instead of every branch alongside pull_request.
