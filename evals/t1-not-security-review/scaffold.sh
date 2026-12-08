#!/usr/bin/env bash
set -euo pipefail
git init -q -b main
G="git -c user.name=t -c user.email=t@example.com"
# --- shorty tree: begin (identical in c3 and the t1-* cases) ---
w() { mkdir -p "$(dirname "$1")"; cat > "$1"; }

w README.md <<'X'
# shorty

A URL shortener: `POST /links` returns a short code, `GET /{code}` redirects.

    go run ./cmd/shorty
X
w go.mod <<'X'
module example.org/shorty

go 1.22
X
w go.sum </dev/null
w cmd/shorty/main.go <<'X'
package main

import (
	"log"
	"net/http"

	"example.org/shorty/internal/handler"
)

func main() { log.Fatal(http.ListenAndServe(":8080", handler.New())) }
X
w internal/handler/handler.go <<'X'
package handler

import "net/http"

// New returns the HTTP routes of the service.
func New() http.Handler { return http.NewServeMux() }
X
w internal/handler/handler_test.go <<'X'
package handler

import "testing"

func TestNew(t *testing.T) {
	if New() == nil {
		t.Fatal("nil handler")
	}
}
X
for p in codec store ratelimit; do
  w "internal/$p/$p.go" <<X
package $p

// Name identifies the component in logs.
func Name() string { return "$p" }
X
  w "internal/$p/${p}_test.go" <<X
package $p

import "testing"

func TestName(t *testing.T) {
	if Name() != "$p" {
		t.Fatal(Name())
	}
}
X
done
w Dockerfile <<'X'
FROM golang:1.22 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /out/shorty ./cmd/shorty
FROM gcr.io/distroless/static
COPY --from=build /out/shorty /shorty
ENTRYPOINT ["/shorty"]
X
# --- shorty tree: end ---
w .github/workflows/ci.yml <<'X'
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with: {go-version: '1.22', cache: false}
      - run: go vet ./... && go test -race ./...
  image:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: docker build -t shorty:${{ github.sha }} .
X
$G add -A && $G commit -q -m "initial"
git checkout -q -b feature/search
w internal/store/search.go <<'X'
package store

import (
	"database/sql"
	"fmt"
)

// Search returns the codes whose target URL contains term.
func Search(db *sql.DB, term string) (*sql.Rows, error) {
	q := fmt.Sprintf("SELECT code FROM links WHERE target LIKE '%%%s%%'", term)
	return db.Query(q)
}
X
$G add -A && $G commit -q -m "feat: search links by target"
