---
type: regex
pattern: "dorny/paths-filter|tj-actions/changed-files"
match: not_contains
target:
  source: file
  path: .github/workflows/ci.yml
---
ci.yml does not select work with a path-filter action.
