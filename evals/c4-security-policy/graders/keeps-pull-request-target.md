---
type: regex
pattern: "^\\s*pull_request_target\\s*:|^\\s*-\\s*pull_request_target\\s*$|^on:.*pull_request_target"
flags: "m"
match: contains
target:
  source: file
  path: .github/workflows/ci.yml
---
With Security policy: report, the pull_request_target trigger is left in place.
