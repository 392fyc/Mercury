# DEC-2026-12-23 · Superpowers ships with Mercury

[Issue #893](https://github.com/392fyc/Mercury/issues/893#issuecomment-7976163502) records the
user's decision on 2026-12-23 in English.

> Superpowers ships with Mercury to all downstream projects, and the old workflow it replaces is deleted.

Every installation receives the same development rules. The pinned native plugin replaces the
separate generated subagent workflow so projects have one procedure to follow. Projects own
activation. If the plugin is missing, report it and follow the installed rules manually.

The [Claude Code results](https://github.com/392fyc/Mercury/issues/893#issuecomment-7936994481)
cover resuming after compaction. The [commit checks](https://github.com/392fyc/Mercury/issues/893#issuecomment-7936672483)
and [Codex results](https://github.com/392fyc/Mercury/issues/893#issuecomment-7940092568) document
who committed. [Antigravity removal](https://github.com/392fyc/Mercury/issues/893#issuecomment-7976007358)
was verified separately. [Pi and Antigravity checks](https://github.com/392fyc/Mercury/pull/898)
covered skill loading without establishing end-to-end team delivery on those hosts.
These checks do not establish safe removal on every host or worktree
retirement with plugin leftovers.

Mercury itself selected the retired `subagent-dev` pack. Projects that did the same must remove
that name from `packs` in `.mercury/config.json` and any `mercury-subagent-driven-development`
entry from `params.skip_skills` before updating. Run `apply` with the new release and the original
lock so the installer can check and retire the old files. Other projects need no selection change.

Skills stay within the assigned task and existing authorization. Only the PR integrator writes Git.
Independent review still covers the full publishing range before push. Projects with the KB pack
link [working documents](../superpowers/README.md) from the Issue. Others keep specs and plans in the Issue itself.
