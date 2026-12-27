# Mercury

Mercury is a light harness for AI coding agents. It gives Claude Code, Codex, Pi and similar tools one set of
project rules, and each tool the roles, skills and checks that it supports, so that they can work in one project for a
long time without losing quality. You install it into a project as files. There is no app to start and no service to run.

Mercury builds only what the tools themselves and other projects do not offer:

- Each tool keeps its own permissions, skills and subagents. Mercury configures them.
- Sessions, agents working in parallel, messages between agents and the GUI come from
  [Paseo](https://github.com/getpaseo/paseo) ([decision](docs/03-decisions/DEC-2026-11-30-paseo-orchestration-upstream.md)).
- The way an agent designs, plans, tests and reviews its work comes from
  [Superpowers](packs/superpowers/UPSTREAM.md) ([decision](docs/03-decisions/DEC-2026-12-23-superpowers.md)).
- Memory is kept in files. There is no database and no vector search.

The [current principles](docs/01-rules/principles.md) (in Chinese) say what belongs in Mercury and what does not.

## Packs

A pack is one part of Mercury that you can install. `core` and `superpowers` come with every installation. You choose
the others, and you can remove each of them on its own.

| Pack | What it adds to your project |
|---|---|
| `core` | The rules for tasks, evidence and review, five roles (`mercury-dev`, `mercury-research`, `mercury-reviewer`, `mercury-acceptance`, `mercury-design`), guards that keep read-only roles from writing and stop endless waits, and skills for handoff, web research, images and test files |
| `superpowers` | The project settings for the Superpowers plugin, and the rules for using it in a team. You install the plugin yourself |
| `git-safe` | Git commands that refuse unsafe actions, checks before a merge, and cleanup of worktrees |
| `kb` | Conventions, templates and a checker for a knowledge base in the project |
| `paseo` | Rules and quota information for a team of agents that work together in Paseo |
| `graphify` | A skill that follows references between code and documents |
| `plan` | A skill that writes an implementation plan as an interactive page in Chinese |
| `deploy` | Workflows that open a pull request in your project when Mercury has a new release |

## Install it in a project

You need Git and Python 3.11 or later. The first `install` command only prints the plan.

```bash
git clone https://github.com/392fyc/Mercury.git
cd Mercury
python tools/mercury.py install --target <project> --packs core,kb --dry-run
python tools/mercury.py install --target <project> --packs core,kb
```

Then commit the new files in your project. The [pack guide](packs/README.md) covers settings, updates and removal.

## Work on Mercury

1. Read [`AGENTS.md`](AGENTS.md). Claude Code and Codex load it by themselves.
2. Find your task in [`docs/README.md`](docs/README.md). It names what to read first.
3. Start from a GitHub Issue. Every change reaches `master` through a pull request
   ([Git workflow](docs/02-guides/git-flow.md)).
4. Change the sources in `packs/`, then run `python tools/mercury.py apply --target .`. It writes the copies in
   `.mercury/packs/` and the `mercury-*` files of each tool. Do not edit those by hand.

The [architecture guide](docs/02-guides/architecture.md) (in Chinese) explains the directories.

## License

MIT, see [LICENSE](LICENSE).
