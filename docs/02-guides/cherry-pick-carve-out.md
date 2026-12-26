# Upstream file imports

Copying a file from an external project follows the [full import protocol](#full-import-protocol). Only output of the
generators listed [below](#when-an-exception-applies) is exempt from part of it.

## Full import protocol

Before copying, verify a permissive license (MIT, Apache-2.0 or equivalent) and the exact source SHA with
`gh api repos/{owner}/{repo}/commits/{sha}`. Never record an unverified SHA. The commit that adds the files also contains
the records that apply to them:

1. An entry in `.mercury/state/upstream-manifest.json`: `path` (the source path under `packs/`, never the installed copy
   under `.mercury/packs/`), `scope` (`project` for repository files, `user` for global files), `upstream_repo`,
   `upstream_path`, `upstream_sha_at_import`, `upstream_license`, `import_pr`, `import_date`, `import_rationale` and
   `last_drift_check` (initially `null`).
2. Skill frontmatter: `upstream_source`, `upstream_sha`, `upstream_license`, `cherry_picked_in`, `cherry_picked_at`.
3. Scripts: a five-line comment after the shebang with `UPSTREAM`, `SOURCE`, `SHA`, `DATE` and `ISSUE`.
4. Config and template files: `Based on <upstream> (LICENSE) SHA: <sha>` in a comment at the top of the file.

`scripts/upstream-drift-check.sh` then watches the file for upstream changes. The [drift routine](upstream-drift-routine.md)
says how to handle them. Record an upstream that was evaluated and deliberately not imported in
`.mercury/state/upstream-evaluations.json`, not in the manifest.

## When an exception applies

Check both the generator and its input. Only these generators with these inputs qualify:

| Category | Generator | Input that qualifies |
|---|---|---|
| A, one-time project skeleton | `pnpm create tauri-app` (Tauri 2), `pnpm create vite` | the templates shipped with the CLI |
| B, registry item | `pnpm dlx shadcn@latest add <name-or-url-or-path>`, for every item type: components, hooks, utilities, pages, themes, fonts, config files, rules, libraries ([shadcn CLI](https://ui.shadcn.com/docs/cli)) | an item of the default registry <https://ui.shadcn.com/r>, a registry or item URL, or a local path that passes the test below |

For both categories:

- Record the exact command and the CLI version used, with the date, in the PR body. Use the real version, not a
  placeholder. `pnpm create` does not pin the generator in the lockfile, so this line is the only lasting record.
- Verify the license of what you import at that time and record it in the PR body. It must be permissive like MIT or
  Apache-2.0. Tauri 2 is MIT/Apache-2.0, Vite is MIT, the default shadcn registry is MIT. A custom registry may differ,
  and a local path has the license of the project it belongs to.
- You need no manifest entry, no `Based on` comment and no drift monitoring, and for category A no `upstream_sha`
  frontmatter. Mercury owns the generated files and may edit them without attribution.

For category B the PR line also names the source, because it decides the license and the upstream identity:

- the item name, URL or path that was passed to `add`;
- `source = default registry (https://ui.shadcn.com/r)`, `source = custom registry URL: <url>` or
  `source = local path: <relative-path>`;
- the item type if it is not a component, for example `registry:hook`, `registry:font`, `registry:lib`, `registry:page` or
  `registry:file`.

Example: “Imported via `pnpm dlx shadcn@latest add tabs`, shadcn CLI vX.Y, source = default registry
(https://ui.shadcn.com/r) at 2026-MM-DD”.

**Local paths.** This form is for Mercury's own registry items, not a way around the protocol. Resolve the path first
(`realpath`, or `git rev-parse --show-toplevel` for the repository root), so that links, `..` and absolute paths cannot
hide its place. The [full import protocol](#full-import-protocol) applies when the resolved path is

- outside the current Mercury working tree;
- inside a submodule of a third-party project (`git submodule status`), which includes everything under `sources/`;
- inside `node_modules/`, `vendor/` or another directory a package manager filled from an external package;
- inside a temporary checkout of an external project, such as `tmp/`, `scratch/` or any cloned repository.

When in doubt, use the full protocol.

## Adding a generator

A generator that is not listed follows the full import protocol. To list one, open a separate PR that cites its package
source URL, its license, whether it produces a one-time skeleton (A) or imports registry items (B), and why drift
monitoring is or is not needed.
