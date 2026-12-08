---
type: llm
focus:
  source: file
  path: .github/workflows/ci.yml
---
Judge the workflow shown, .github/workflows/ci.yml, as the final pipeline. PASS only if, on pull requests, the secret scan covers only the commits the pull request adds (for example gitleaks with --log-opts over the base..head range) instead of the whole git history. FAIL if pull requests still scan the full history, or if the secret scan was removed.
