# Graphify runtime

Graphify v0.9.125, Apache-2.0, is pinned to [9d5aaf128f36a4b58fdff617434b3fb114dbbd19](https://github.com/Graphify-Labs/graphify/commit/9d5aaf128f36a4b58fdff617434b3fb114dbbd19).
Mercury keeps that source in `sources/graphify`. The runtime entry below works in downstream checkouts without the submodule.
This is the upstream CLI. The Mercury skill supplies usage and maintenance instructions.

Use this prefix for the Graphify commands in the skill, or use a local Graphify executable verified to come from the same commit.

```sh
uvx --from git+https://github.com/Graphify-Labs/graphify.git@9d5aaf128f36a4b58fdff617434b3fb114dbbd19 graphify
```

The first run may download the pinned source and its dependencies into uv's cache. The graph commands in this pack use local structural extraction.
Mercury maintainers track the runtime pin in the upstream manifest and the source in `mercury.json`.
Project agents inherit upgrades through the normal Mercury release and installer.
