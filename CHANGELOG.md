# Changelog

All notable changes to this plugin. Versions follow semantic versioning; in 0.x a minor version may be incompatible.

## 0.2.0

Interface contract 0.4 (principles 0.5, taxonomy 0.6), checked against `filierai-hub` v0.3.0.

### delivery

- Verification sized to the change, with the full verification moved, never dropped. The rule catalog gains a
  *Patterns* field citing the shared efficiency patterns each rule realizes.
- OPS-D6 rewritten: the depth of verification follows the branch role declared in the new tailoring key `branches`
  (`full`, `scoped`, or `light` with `deferred` jobs), and what a reduced verification left out runs later.
  `safety_net` gains `scheduled-run`.
- OPS-D3: a scheduled run diffs against its last successful run instead of running everything.
- OPS-D4: the aggregate check also accepts the skips of declared deferred jobs.
- New rules: OPS-D13 (a promotion to pre-production or production runs every job and blocks), OPS-D14
  (documentation-only changes run only the documentation's checks, a single service included), OPS-D15 (the
  scheduled run verifies what changed since its last successful run).
- The `delivery-map` check validates the declared branches and their deferred jobs.
- `ci_metrics.py` reports the repository's Actions caches by the ref that saved them; recordings gain
  `caches.json`, and older recordings still replay.
- Execution traces: with `HARNESS_TRACE_DIR` set, `ci_metrics.py`, `migrate_tailoring.py` and `delivery_gates.py`
  append one event per run to `ops-skills.jsonl`. The skill's own run writes no event yet (declared as a known
  deviation).
- `migrate_tailoring.py` keeps keys it does not know and reads values wrapped over several lines.
- Tailoring files with their keys outside the front matter are rewritten into it, keeping every value.

## 0.1.0

- `delivery` skill with the `delivery-reviewer` agent, gate checks and run metrics; interface contract 0.3.
