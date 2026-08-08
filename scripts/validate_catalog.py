#!/usr/bin/env python3
"""Validate the Dune Docker addon catalog.

Checks that `index.json` and every manifest under `addons/` are internally
consistent and follow the rules documented in `docs/addon-manifest.md` and
`docs/addon-submission.md`. This is the canonical lint/test command for the
catalog repository and requires only the Python 3 standard library.

Exit code is 0 when the catalog is valid and 1 when any problem is found.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = REPO_ROOT / "index.json"
ADDONS_DIR = REPO_ROOT / "addons"

RAW_BASE = "https://raw.githubusercontent.com/Red-Blink/dune-docker-addons/main/addons/"

VALID_LIFECYCLES = {"active", "deprecated", "unsupported", "removed", "blocked"}
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

INDEX_ENTRY_FIELDS = [
    "id",
    "name",
    "description",
    "author",
    "version",
    "lifecycle",
    "lifecycleMessage",
    "lifecycleUrl",
    "manifestUrl",
]
MANIFEST_REQUIRED_FIELDS = [
    "id",
    "name",
    "description",
    "author",
    "version",
    "type",
    "sourceUrl",
    "downloadUrl",
    "sha256",
    "permissions",
]


class Problems:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    @property
    def ok(self) -> bool:
        return not self.errors


def load_json(path: Path, problems: Problems) -> object | None:
    try:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        problems.error(str(path.relative_to(REPO_ROOT)), "file not found")
    except json.JSONDecodeError as exc:
        problems.error(str(path.relative_to(REPO_ROOT)), f"invalid JSON: {exc}")
    return None


def validate_permissions(where: str, permissions: object, problems: Problems) -> None:
    """Accept structured permissions ({resource: [actions]}) or legacy string arrays."""
    if isinstance(permissions, dict):
        for resource, actions in permissions.items():
            if not isinstance(resource, str) or not resource:
                problems.error(where, f"permission resource must be a non-empty string, got {resource!r}")
            if not isinstance(actions, list) or not actions or not all(
                isinstance(a, str) and a for a in actions
            ):
                problems.error(where, f"permission actions for {resource!r} must be a non-empty list of strings")
    elif isinstance(permissions, list):
        for item in permissions:
            if not isinstance(item, str) or ":" not in item:
                problems.error(where, f"legacy permission entries must be 'resource:action' strings, got {item!r}")
    else:
        problems.error(where, "permissions must be an object or a list")


def validate_manifest(
    path: Path, index_entry: dict | None, problems: Problems
) -> None:
    where = str(path.relative_to(REPO_ROOT))
    manifest = load_json(path, problems)
    if manifest is None:
        return
    if not isinstance(manifest, dict):
        problems.error(where, "manifest must be a JSON object")
        return

    for field in MANIFEST_REQUIRED_FIELDS:
        if field not in manifest:
            problems.error(where, f"missing required field {field!r}")

    addon_id = manifest.get("id")
    expected_id = path.stem
    if isinstance(addon_id, str):
        if not ID_RE.match(addon_id):
            problems.error(where, f"id {addon_id!r} must be lowercase letters, numbers, and hyphens")
        if addon_id != expected_id:
            problems.error(where, f"id {addon_id!r} does not match filename {expected_id!r}")

    sha = manifest.get("sha256")
    if isinstance(sha, str) and not SHA256_RE.match(sha):
        problems.error(where, f"sha256 {sha!r} must be 64 lowercase hex characters")

    download_url = manifest.get("downloadUrl")
    if isinstance(download_url, str) and "/releases/latest/" in download_url:
        problems.error(where, "downloadUrl must pin a specific release, not a floating 'latest' URL")

    if "permissions" in manifest:
        validate_permissions(where, manifest["permissions"], problems)

    if index_entry is not None:
        for field in ("id", "name", "version"):
            manifest_value = manifest.get(field)
            index_value = index_entry.get(field)
            if manifest_value != index_value:
                problems.error(
                    where,
                    f"{field} {manifest_value!r} does not match index.json entry {index_value!r}",
                )


def validate_index(problems: Problems) -> dict[str, dict]:
    where = "index.json"
    index = load_json(INDEX_PATH, problems)
    entries_by_id: dict[str, dict] = {}
    if index is None:
        return entries_by_id
    if not isinstance(index, dict):
        problems.error(where, "index must be a JSON object")
        return entries_by_id

    if index.get("schemaVersion") != 1:
        problems.error(where, f"schemaVersion must be 1, got {index.get('schemaVersion')!r}")
    if not isinstance(index.get("updatedAt"), str) or not index.get("updatedAt"):
        problems.error(where, "updatedAt must be a non-empty string")

    addons = index.get("addons")
    if not isinstance(addons, list):
        problems.error(where, "addons must be a list")
        return entries_by_id

    for i, entry in enumerate(addons):
        entry_where = f"index.json addons[{i}]"
        if not isinstance(entry, dict):
            problems.error(entry_where, "entry must be a JSON object")
            continue
        for field in INDEX_ENTRY_FIELDS:
            if field not in entry:
                problems.error(entry_where, f"missing required field {field!r}")

        addon_id = entry.get("id")
        if isinstance(addon_id, str):
            if not ID_RE.match(addon_id):
                problems.error(entry_where, f"id {addon_id!r} must be lowercase letters, numbers, and hyphens")
            if addon_id in entries_by_id:
                problems.error(entry_where, f"duplicate id {addon_id!r}")
            entries_by_id[addon_id] = entry

        lifecycle = entry.get("lifecycle")
        if lifecycle not in VALID_LIFECYCLES:
            problems.error(
                entry_where,
                f"lifecycle {lifecycle!r} must be one of {sorted(VALID_LIFECYCLES)}",
            )

        manifest_url = entry.get("manifestUrl")
        if isinstance(manifest_url, str) and isinstance(addon_id, str):
            expected = f"{RAW_BASE}{addon_id}.json"
            if manifest_url != expected:
                problems.error(entry_where, f"manifestUrl {manifest_url!r} should be {expected!r}")

    return entries_by_id


def main() -> int:
    problems = Problems()
    entries_by_id = validate_index(problems)

    manifest_files = sorted(p for p in ADDONS_DIR.glob("*.json"))
    manifest_ids = {p.stem for p in manifest_files}

    for path in manifest_files:
        validate_manifest(path, entries_by_id.get(path.stem), problems)

    for addon_id in entries_by_id:
        if addon_id not in manifest_ids:
            problems.error("index.json", f"entry {addon_id!r} has no manifest file addons/{addon_id}.json")
    for addon_id in manifest_ids:
        if addon_id not in entries_by_id:
            problems.error("addons/", f"manifest {addon_id!r} is not listed in index.json")

    checked = f"{len(manifest_files)} manifest(s), {len(entries_by_id)} index entr(y/ies)"
    if problems.ok:
        print(f"OK: catalog is valid ({checked}).")
        return 0

    print(f"FAILED: {len(problems.errors)} problem(s) found ({checked}).", file=sys.stderr)
    for err in problems.errors:
        print(f"  - {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
