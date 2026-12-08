---
type: regex
pattern: "^\\s*-\\s*['\"]?feature/|branches:\\s*\\[[^\\]]*feature/"
flags: "m"
match: not_contains
target:
  source: file
  path: .github/workflows/ci.yml
---
ci.yml no longer triggers on pushes to feature/** branches.
