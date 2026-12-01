# Project lane registry template

Installed by Mercury (pack `lanes`). The project names one registry, one private lane directory per lane, and
an ignored work area. It also names the transport for peer messages. Mercury resolves the registry with `.mercury/packs/lanes/scripts/lane-paths.sh lanes-file`.
Use the registry named by the project. When using the Mercury resolver's default path, keep the canonical
main checkout path in the `main` entry so the resolver can distinguish colliding project names.

In the registry, give each lane one section under a heading containing its id. Follow the
[lane contract](mercury-lane-contract.md#session-identity-and-state) to identify obsolete entries.
This example uses placeholders for all project values.

~~~markdown
# Lane registry

### `<lane-id>`

- **Status**: <active or paused>
- **Harness**: <lead harness>
- **User declaration**: “<exact user quote authorizing this state>”
- **Peers**: <allowed peer lane ids, or none>
- **Integration and Git writes**: <agent named below, or omit to use the lead harness>
- **Worktree path**: <main checkout path for the main lane when the resolver uses it; kept when the lane closes>
- **Short name**: <optional suffix for task branches>
- **Agents**:
  - <agent name> | Harness: <harness> | Transport agent ID: <optional id, e.g. Paseo agent ID> | Roles: <roles>
~~~

Assign one or more roles per agent from design, implementation, verification, integration and Git writes,
or review. Treat a missing `Harness` on a registered lane or agent entry as `claude`. The `Integration and Git writes` field and role assignments must agree. Only the owning lane updates this section,
with the version precondition in the [lane contract](mercury-lane-contract.md). When a successor takes over, replace the old
agent's entry and every registry reference to it in one update, including `Integration and Git writes`.
The successor starts Git writes only after that update. Keep the old handoff files through the successor's acceptance check, then the
successor owns them and removes those it no longer needs. On closure, preserve
enduring material in Git, the KB, Issues, or PRs. Remove the lane's private directory.
Remove its registry section unless the resolver still uses it. In that case, a closed `main` section keeps
only `Worktree path`. Such a section registers no agents and is not a peer. The receiver rule's `Harness` default does not apply to it.
