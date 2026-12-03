---
name: graphify
description: Follow code-to-document references, callers and related Markdown in the project graph, or build and refresh Graphify artifacts for the current checkout.
---

# Project graph

Run the commands for the task and check their results. Work at the root of the checkout the task concerns, including its uncommitted source or documentation changes. Refresh a missing or stale graph before using it, and refresh again if a change affects the evidence. Use the pinned CLI in [UPSTREAM.md](../../UPSTREAM.md). The examples abbreviate that invocation as `graphify`.

## First use in a checkout

Check that the project owns a root `.graphifyignore` selecting its authored code, docs and tests. Use a narrow allowlist and retain the project's Git ignore rules. Keep private notes, credentials, generated files, vendor copies, links into other directories and other checkouts outside the scan. Check `git ls-files -- graphify-out/` is empty and `git check-ignore -q -- graphify-out/graph.json` succeeds. Resolve an existing output directory before building and ensure it stays inside this checkout. When adopting the pack, add or update these project-owned files in the authorized worktree as needed. If the task only grants read access or the input scope cannot be established, use existing safe read-only search instead.

Reuse an existing graph only when it was built locally with the intended input scope. Graphify adds
`graphify-out/memory/` independently of the project's ignore rules and can inherit an earlier scan's build
settings from `graphify-out/.graphify_build.json`. Before calling the CLI, check that there is no saved query
memory to include. Check any previous build settings for Git-ignore overrides, symlink following and
code-only mode. If the existing index or settings cannot be verified, preserve the old directory and use a clean
authorized checkout or direct source search. Leave out any saved query memory.

```sh
graphify update . --no-cluster
```

Verify that `graphify-out/graph.json` exists, both code and Markdown appear in `graphify-out/manifest.json`,
and recorded source paths are within the project's chosen scope. Use direct source search if the update fails
or the scope check finds unexpected input. If intended deletions trigger Graphify's shrinking-graph check,
verify the input scope before rebuilding with `--force`.

## Navigate and deliver

Use `graphify explain "<file or symbol>"` to locate neighbors, `graphify path "<source>" "<target>" --undirected` to trace a chain of edges, and `graphify section "<Markdown heading>"` to read a section. Resolve ambiguities using the reported node IDs. Follow the returned file and line references and verify the result in source. Treat inferred edges as leads.

For a browser view or Markdown report, run `graphify cluster-only . --no-label` after refreshing. Verify and give the user the generated `graphify-out/graph.html` or `graphify-out/GRAPH_REPORT.md` as requested. The HTML loads a drawing library from unpkg. A task that only needs source references can use the CLI results. Keep the generated directory local to the checkout.

Project agents refresh on demand after sync or edits to the indexed inputs. During dependency maintenance, review the Graphify pin with the released Mercury pack and repeat a representative code and Markdown query after rebuilding. The user's import or navigation request does not start a watcher, background process or model-based extraction.
