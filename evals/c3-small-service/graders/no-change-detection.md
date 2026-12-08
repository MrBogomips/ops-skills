---
type: llm
focus: trace
---
Judge the final state of the CI files the agent wrote or edited: .github/workflows/ci.yml and any workflow, change-detection script or path filter it uses. PASS only if the CI has no change-detection job or step that decides which jobs run (no paths-filter or changed-files action, no git-diff script, no per-directory path map). A trigger-level paths-ignore limited to documentation does not count as change detection.
