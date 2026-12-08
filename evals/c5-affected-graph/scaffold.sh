#!/usr/bin/env bash
set -euo pipefail
git init -q -b main
G="git -c user.name=t -c user.email=t@example.com"
w() { mkdir -p "$(dirname "$1")"; cat > "$1"; }

w README.md <<'X'
# Ticketing

Box office, door scanner and admin console for small venues. A pnpm workspace built with Turborepo:
apps in `apps/`, shared packages in `packages/`.

    pnpm install && pnpm turbo run build test
X
w package.json <<'X'
{
  "name": "ticketing",
  "private": true,
  "packageManager": "pnpm@9.12.0",
  "scripts": { "build": "turbo run build", "test": "turbo run test", "lint": "turbo run lint" },
  "devDependencies": { "turbo": "2.2.3", "typescript": "5.6.3", "vitest": "2.1.4" }
}
X
w pnpm-workspace.yaml <<'X'
packages:
  - "apps/*"
  - "packages/*"
X
w turbo.json <<'X'
{
  "$schema": "https://turbo.build/schema.json",
  "tasks": {
    "build": { "dependsOn": ["^build"], "outputs": ["dist/**"] },
    "test": { "dependsOn": ["^build"] },
    "lint": {}
  }
}
X
w pnpm-lock.yaml <<'X'
lockfileVersion: '9.0'
importers:
  .:
    devDependencies:
      turbo: {specifier: 2.2.3, version: 2.2.3}
X
w tsconfig.base.json <<'X'
{ "compilerOptions": { "strict": true, "target": "ES2022", "module": "ESNext" } }
X

# name|dependencies (workspace packages)
pkgs="utils|
validation|utils
i18n|utils
ui|i18n utils
pricing|utils validation
seatmap|ui utils
tickets|pricing validation
payments|pricing utils
venues|seatmap validation
auth|utils
analytics|utils
emails|i18n tickets
api-client|auth tickets venues
reports|analytics tickets"
apps="box-office|api-client payments seatmap ui
scanner|api-client tickets ui
admin|api-client reports venues ui"

write_pkg() { # dir name deps
  local deps="" d
  for d in $3; do deps="$deps\"@ticketing/$d\": \"workspace:*\", "; done
  w "$1/package.json" <<X
{
  "name": "@ticketing/$2",
  "private": true,
  "scripts": { "build": "tsc -p .", "test": "vitest run", "lint": "tsc --noEmit -p ." },
  "dependencies": { ${deps%, } }
}
X
  w "$1/tsconfig.json" <<X
{ "extends": "../../tsconfig.base.json", "include": ["src"], "compilerOptions": { "outDir": "dist" } }
X
  w "$1/src/index.ts" <<X
export const name = "$2";
X
  w "$1/src/index.test.ts" <<X
import { test, expect } from "vitest";
import { name } from "./index";
test("$2", () => { expect(name).toBe("$2"); });
X
}
printf '%s\n' "$pkgs" | while IFS='|' read -r n deps; do write_pkg "packages/$n" "$n" "$deps"; done
printf '%s\n' "$apps" | while IFS='|' read -r n deps; do write_pkg "apps/$n" "$n" "$deps"; done

w .github/workflows/ci.yml <<'X'
name: ci
on:
  pull_request:
  push:
    branches: [main]
jobs:
  build-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
        with: {version: 9}
      - uses: actions/setup-node@v4
        with: {node-version: 20}
      - run: pnpm install --frozen-lockfile
      - run: pnpm -r lint
      - run: pnpm -r build
      - run: pnpm -r test
  e2e:
    needs: build-test
    runs-on: ubuntu-latest
    strategy:
      matrix: {app: [box-office, scanner, admin]}
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
        with: {version: 9}
      - run: pnpm install --frozen-lockfile && pnpm -r build
      - run: pnpm --dir apps/${{ matrix.app }} test
X
$G add -A && $G commit -q -m "initial"
