---
name: graphify
description: Follow code-to-document references, callers and related Markdown in the project graph, or build and refresh Graphify artifacts for the current checkout.
---

# Project graph

Run commands at the root of the checkout the task concerns, including its uncommitted source or
documentation changes. For this skill, the generated entry's relative-path instruction applies only to
skill resources, such as [UPSTREAM.md](../../UPSTREAM.md). Resolve command paths and project input and
output paths against the checkout root. Use the pinned CLI in `UPSTREAM.md` and check the command
results. The examples abbreviate the invocation as `graphify`. Refresh a missing or stale graph before
using it, and refresh again if a change affects the evidence.

## First use in a checkout

Check that the project owns a root `.graphifyignore` selecting its authored code, docs and tests.
Use a narrow allowlist and retain the project's Git ignore rules. Keep private notes, credentials,
generated files, vendor copies, links into other directories and other checkouts outside the scan.
When adopting the pack, add or update these project-owned files in the authorized worktree as needed.

Before invoking Graphify, including for queries, check that `GRAPHIFY_OUT` is unset or exactly
`graphify-out`. For an override, use direct source search. Verify `git ls-files -- graphify-out/`
is empty and `git check-ignore -q -- graphify-out/` succeeds for the whole output directory.
If it exists, check that it resolves within this checkout and that the directory and its contents
contain no symlinks or junctions. Use direct source search if any check fails, the task only grants
read access, or the input scope cannot be established.

Reuse an existing graph only when it was built locally with the intended input scope. Graphify adds
`graphify-out/memory/` independently of the project's ignore rules and can inherit an earlier scan's build
settings from `graphify-out/.graphify_build.json`. Before calling the CLI, check that there is no saved query
memory to include. Check any previous build settings for Git-ignore overrides, symlink following and
code-only mode. If the existing index or settings cannot be verified, preserve the old directory and search
the task's current worktree directly, including its uncommitted code and documentation. Leave out any saved
query memory.

```sh
graphify update . --no-cluster
```

Verify that `graphify-out/graph.json` exists and that `graphify-out/manifest.json` includes the input types
the project selected. A scope with code and Markdown should include both. Check that every recorded source
path is within the project's chosen scope. Use direct source search if the update fails or the scope check
finds missing or unexpected input. If intended deletions trigger Graphify's shrinking-graph check, verify the
input scope before rebuilding with `--force`.

## Navigate and deliver

Use `graphify explain "<file or symbol>"` to locate neighbors, `graphify path "<source>" "<target>" --undirected` to trace a chain of edges, and `graphify section "<Markdown heading>"` to read a section. Resolve ambiguities using the reported node IDs. Follow the returned file and line references and verify the result in source. Treat inferred edges as leads.

For a Markdown report, run `graphify cluster-only . --no-label --no-viz` after refreshing and verify
`graphify-out/GRAPH_REPORT.md`. If a browser view is requested for public input, use
`graphify cluster-only . --no-label` and verify `graphify-out/graph.html`. The HTML contains graph data
and may load JavaScript from unpkg. For private or uncertain input, use the local Markdown report or
CLI results. After generating artifacts, confirm
`git ls-files --others --exclude-standard -- graphify-out/` is empty. Fix an incomplete ignore rule within
the project's authorization before delivery. Keep graph artifacts local to the checkout.

Project agents refresh on demand after sync or edits to the indexed inputs. During dependency maintenance, review the Graphify pin with the released Mercury pack and repeat a representative code and Markdown query after rebuilding. The user's import or navigation request does not start a watcher, background process or model-based extraction.
