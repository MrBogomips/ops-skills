# Caches

Rule: every run restores; only runs triggered by a push to the integration branch (after a merge) save.

Why, on GitHub Actions: a cache saved by a pull request run is scoped to that pull request's ref. Other pull requests
and the integration branch cannot read it, yet it counts against the repository's cache quota, and the eviction it
causes removes entries the integration branch saved, the ones every pull request restores from. Pull request saves
therefore slow down the other pull requests.

Trade-off to state in the proposal: a pull request that changes a lockfile or a tool version restores only a partial
match, and runs cold on each push until it is merged and the integration branch saves the new key. When a cold
install dominates such pull requests and they are frequent, a pull-request-scoped save for that one cache is a
deliberate exception: name it, with its cost.

## Inventory every writer

Look for every step that can save a cache, not only the explicit cache steps. Check each action's current
documentation for its defaults at the time of use: they change between major versions.

| Writer | When it saves | Make it read-only on pull requests |
|---|---|---|
| The combined `actions/cache` action | at the end of every job whose key missed, on any event | Replace it with `actions/cache/restore` everywhere and `actions/cache/save` under a branch condition |
| `setup-go` | built-in cache, on by default | `cache: false`, then restore and save as above |
| `setup-node` | when `cache:` is set; for npm also automatically when `package.json` declares npm as its package manager | Remove `cache:`, set `package-manager-cache: false`, then restore and save |
| `setup-python`, `setup-java`, `setup-dotnet` and other setup actions with a `cache:` input | when `cache:` is set | Remove `cache:`, then restore and save |
| Third-party actions with their own cache | per action | Use the action's own read-only or save switch (an input such as `save-if` or `cache-read-only`) driven by the branch condition, when it has one; otherwise disable its cache and restore and save |
| Docker builds (`cache-to`) | whenever `cache-to` is set | `cache-from` everywhere; `cache-to` only in the build that publishes from the integration branch |
| Remote caches of build tools | when the job has write credentials | Read-only credentials on pull requests, write credentials only on the integration branch |

A setup action whose `cache:` line was merely removed may still save: check its default before calling the cache
disabled.

Keep a `push` trigger on the integration branch for the save steps, even with a merge queue: `merge_group` runs are
not on the integration branch, so without that trigger no run ever saves and every run starts cold.

## Paths once the built-in cache is off

Ask the tool for its cache directories instead of hard-coding them, and pass the answer as a step output:

| Ecosystem | Command |
|---|---|
| Go | `go env GOCACHE GOMODCACHE` |
| npm | `npm config get cache` |
| pnpm | `pnpm store path` |
| Yarn | `yarn config get cacheFolder` (Berry) or `yarn cache dir` (classic) |
| pip | `pip cache dir` |
| uv | `uv cache dir` |
| Poetry | `poetry config cache-dir` |
| NuGet | `dotnet nuget locals global-packages --list` (strip the `global-packages:` label) |

## Keys

- Key: runner OS, tool version (read from the same file the setup step reads) and the hash of the lockfiles.
- Restore keys: the same prefix without the lockfile hash, so a changed lockfile still gets a partial match.
- Save only when the restore missed the exact key: cache entries are immutable, so saving an existing key is
  refused with a warning after the archive has already been built.

## Example: the ingest service of a weather telemetry platform

`<ref>` stands for the version or commit SHA the project pins, per its security policy.

```yaml
- uses: actions/setup-go@<ref>
  with:
    go-version-file: ingest/go.mod
    cache: false
- id: gopaths
  run: |
    echo "build=$(go env GOCACHE)" >> "$GITHUB_OUTPUT"
    echo "mod=$(go env GOMODCACHE)" >> "$GITHUB_OUTPUT"
- id: gocache
  uses: actions/cache/restore@<ref>
  with:
    path: |
      ${{ steps.gopaths.outputs.build }}
      ${{ steps.gopaths.outputs.mod }}
    key: go-${{ runner.os }}-${{ hashFiles('ingest/go.mod', 'ingest/go.sum') }}
    restore-keys: go-${{ runner.os }}-
- run: go test ./...
  working-directory: ingest
- if: >-
    github.event_name == 'push'
    && github.ref == format('refs/heads/{0}', github.event.repository.default_branch)
    && steps.gocache.outputs.cache-hit != 'true'
  uses: actions/cache/save@<ref>
  with:
    path: |
      ${{ steps.gopaths.outputs.build }}
      ${{ steps.gopaths.outputs.mod }}
    key: go-${{ runner.os }}-${{ hashFiles('ingest/go.mod', 'ingest/go.sum') }}
```

The image build of the same service reads the layer cache everywhere and writes it only when it publishes from the
integration branch. Gate `push` and `cache-to` on the event and the branch, never on the event alone: a push trigger
that also lists other branches or tags would publish and write the cache from them. `env` values are strings, so
compare with `'true'`; an empty `cache-to` exports nothing:

```yaml
image:
  runs-on: ubuntu-latest
  env:
    PUBLISH: ${{ github.event_name == 'push' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch) }}
  steps:
    - uses: docker/build-push-action@<ref>
      with:
        context: ingest
        push: ${{ env.PUBLISH == 'true' }}
        cache-from: type=gha,scope=ingest
        cache-to: ${{ env.PUBLISH == 'true' && 'type=gha,mode=max,scope=ingest' || '' }}
```
