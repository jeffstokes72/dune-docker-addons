# Dune Docker Addons

Community addon index for Dune Docker Console.

This repository is the reviewed addon list used by Dune Docker Console. It does not host addon source code. Addon source code should live in each developer's own addon repository, while this repo points to reviewed release manifests and packages.

## Addon Authors

Start from the addon template repo:

```text
https://github.com/Red-Blink/dune-docker-addon-template
```

Build and release your addon from your own repository. To list it here, add a manifest under `addons/` and include it in `index.json`.

See `docs/addon-submission.md` and `docs/addon-manifest.md` for the expected format.

## Validating the Catalog

Before opening a pull request, validate that `index.json` and every manifest under `addons/` are consistent and follow the documented rules:

```bash
python3 scripts/validate_catalog.py
```

The validator uses only the Python 3 standard library (no dependencies to install). It checks required fields, `id`/filename/version consistency between `index.json` and each manifest, lifecycle values, `manifestUrl` targets, SHA-256 formatting, and pinned (non-`latest`) release URLs. It exits non-zero when it finds a problem.

## Addon Lifecycle

The community index can mark addons as `active`, `deprecated`, `unsupported`, `removed`, or `blocked`.

Lifecycle state is managed in this repository, not inside an addon's own `addon.json`. This lets the catalog stop recommending abandoned addons, warn users about unsupported addons, and block unsafe addons while still letting server owners uninstall local copies cleanly.
