from __future__ import annotations

import json
import os
from pathlib import Path

from .manifest import Manifest, debian_version
from .update_plan import Deferred

REASONS = {
    "discovery": "Could not confirm a stable upstream release and its assets.",
    "candidate": "The proposed update failed package validation.",
    "downgrade": "The proposed version is older than the published version.",
    "immutable": "The upstream files changed without a version bump.",
}


def changelog(
    previous: Manifest | None, current: Manifest, deferred: tuple[Deferred, ...],
) -> str:
    before = {pkg.name: pkg for pkg in previous.packages} if previous else {}
    after = {pkg.name: pkg for pkg in current.packages}
    rows = []
    metadata = []
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name), after.get(name)
        old_version = debian_version(old, previous) if old and previous else None
        new_version = debian_version(new, current) if new else None
        old_arches = set(old.targets) if old else set()
        new_arches = set(new.targets) if new else set()
        if old_version == new_version and old_arches == new_arches:
            if old != new:
                metadata.append(f"`{name}`")
            continue
        arches = ", ".join(sorted(new_arches)) or "—"
        if old and new and old_arches != new_arches:
            arches = f"{', '.join(sorted(old_arches))} → {arches}"
        start = f"`{old_version}`" if old_version else "New"
        end = f"`{new_version}`" if new_version else "Removed"
        rows.append(f"| `{name}` | {start} | {end} | {arches} |")
    sections = []
    if rows:
        sections.append("## Package changes\n\n| Package | Previous | Now | Architectures |\n"
                        "| --- | --- | --- | --- |\n" + "\n".join(rows))
    if metadata:
        sections.append("**Metadata refreshed:** " + ", ".join(metadata))
    if not sections:
        sections.append("Repository metadata republished. Package versions are unchanged.")
    if deferred:
        lines = [f"- `{item.name}` stays at `{debian_version(after[item.name], current)}`. "
                 f"{REASONS[item.stage]}" for item in deferred]
        sections.append("## Updates held back\n\n" + "\n".join(lines))
    return "\n\n".join(sections)


def emit_release(
    release_id: str, previous: Manifest | None, current: Manifest, deferred: tuple[Deferred, ...] = (),
) -> None:
    output = os.environ.get("GITHUB_OUTPUT")
    if not output:
        return
    body = changelog(previous, current, deferred)
    payload = {"id": release_id, "body": body}
    with Path(output).open("a", encoding="utf-8") as stream:
        print("release=" + json.dumps(payload), file=stream)
