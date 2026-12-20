# How the KB framework was chosen · 2026-12-20

[Research and verdict for #888](https://github.com/392fyc/Mercury/issues/888#issuecomment-7883294434).
Claude surveyed published practice, Codex inspected the repositories, and Gemini evaluated both reports.
The [decision](../03-decisions/DEC-2026-12-20-kb-framework.md) governs subsequent work.

## What we observed

At [60742c5](https://github.com/392fyc/Mercury/tree/60742c5b7d18cb0f82d335390f06448ac27daff1/docs),
the KB passed its mechanical checks. Yet its [only listed task](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/00-progress/README.md#L10)
was [closed](https://github.com/392fyc/Mercury/issues/833). Keeping the list in sync would require an
unrelated commit whenever an Issue closed without a PR.

To reproduce the inventory in that revision, list tracked Markdown under `docs/` and count Git blob
bytes, excluding README indexes from the byte ratio. Of 51 pages, 9 were indexes. Research occupied
441,688 of 564,108 body bytes (78.3%). All seven pages naming the retired team registry were there.
For example, the [cross-host proposal](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/04-research/mercury/issue-599-cross-harness-lane-isolation-2026-09.md#L38-L44)
described a registry absent from the checkout. Searching for earlier instructions could surface that answer.

Starting at the entry, traverse local Markdown links from `packs/kb/scripts/kb_check.py`'s `links()`
breadth first. Resolve each against its page and keep only other KB Markdown files. All pages were
reachable, but 23 needed three links and two needed four. This measures navigation cost alone.

Two downstream checkouts used the same released pack. One routed progress to GitHub and tested its
entry paths. The other linked a project milestone page from 13 places, including test and decision
material. Both passed the same checker. Their copied PR templates omitted the current `Open:` field.
This small read-only sample shows why forcing a folder change or replacing copied templates can break
working projects. Recheck a consumer's own routes, tests and templates before migrating it.

## Comparing options

| Observation from published practice | Fit for Mercury | Cost or limit |
|---|---|---|
| [OpenAI's engineering account](https://openai.com/index/harness-engineering/) uses a short entry, checked references and plans proportional to the work. | Link from the entry to the governing text. Keep long plans in Issue comments. | Reviewing the full task requires following the Issue and PR. |
| [Anthropic on context](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) describes retrieving context when needed. [Diátaxis](https://diataxis.fr/) organizes by reader need. | Map each task to a first read and authority. Mercury's four classes reflect its own work. | A link helps discovery but cannot ensure correct use. |
| [Copier's update guide](https://copier.readthedocs.io/en/latest/updating/) documents conflicts when evolving templates and local changes overlap. | Keep managed sources separate from local extensions. Inspect `tools/mercury.py` functions `desired_files` and `plan_sections` and the update verifier in `tools/mercury_update.py`. | Project owners must reconcile copied template fields. |

Gemini accepted deleting the duplicate status list, task routes and project ownership. The verdict
ties evidence retention to a live citation and recheckable method, allows short retirements in the
register, puts long plans in comments and exempts automatic updates from task templates. The warning
is advisory. Broader instruction trimming waits for a recall check.

## How to test the assumption

Ask where to verify #833's status, who can authorize an action, which guard checks Git writes and where
the message format is defined. Compare the first source opened, the authority used and correctness
with the same tasks on the baseline. Score a stale source separately from a correct answer.
[Earlier measurements](agent-lookup-measurement-2026-11.md) used short questions and different models.
Neither link counts nor these studies establish an improvement on current development tasks.
