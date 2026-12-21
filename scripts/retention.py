from __future__ import annotations

import argparse
import os
import re
from collections import defaultdict
from typing import Any

from .publish import verify_remote_pool
from .release_verify import read_history, restore_metadata
from .restore_packages import pool_entries
from .storage import S3Source, build_s3_client, inventory
from .upstream_assets import version_key

DEB = re.compile(r"pool/([a-z0-9][a-z0-9+.-]*)_([0-9][A-Za-z0-9.+~-]*-[0-9]+)_(amd64|arm64)\.deb")
INDEX = re.compile(r"indices/(?:amd64|arm64)/SHA256/[0-9a-f]{64}")
METADATA = re.compile(
    r"releases/([A-Za-z0-9][A-Za-z0-9._-]{0,127})/(?:manifest\.json|dists/stable/"
    r"(?:Release|InRelease|Release\.gpg|main/binary-(?:amd64|arm64)/(?:Packages(?:\.gz)?|Release)))"
)


def package_version(version: str) -> tuple[int, ...]:
    upstream, _, revision = version.rpartition("-")
    return (*version_key(upstream), int(revision))


def candidates(keys: set[str], history: list[str], protected: set[str]) -> list[str]:
    if not history or not protected:
        raise ValueError("cannot prune without a verified release")
    groups: dict[tuple[str, str], list[tuple[tuple[int, ...], str]]] = defaultdict(list)
    obsolete = set()
    for key in keys:
        if match := DEB.fullmatch(key):
            name, version, arch = match.groups()
            try:
                order = package_version(version)
            except ValueError:
                continue
            groups[name, arch].append((order, key))
        elif match := METADATA.fullmatch(key):
            if match[1] not in history:
                obsolete.add(key)
        elif INDEX.fullmatch(key) and key not in protected:
            obsolete.add(key)
    for versions in groups.values():
        confirmed = [order for order, key in versions if key in protected]
        if not confirmed:
            continue
        latest = max(confirmed)
        slots = 3 - len(confirmed)
        older = [
            key for order, key in sorted(versions, reverse=True)
            if order < latest and key not in protected
        ]
        obsolete.update(older[slots:])
    return sorted(obsolete)


def retained_releases(history: list[str], objects: dict[str, dict[str, Any]]) -> list[str]:
    if len(history) == 3:
        return history
    suffix = "/dists/stable/Release.gpg"
    cutoff = objects[f"releases/{history[-1]}{suffix}"]["LastModified"]
    older = sorted(
        (item["LastModified"], match[1]) for key, item in objects.items()
        if key.endswith(suffix) and (match := METADATA.fullmatch(key))
        and match[1] not in history and item["LastModified"] < cutoff
    )
    return history + [name for _, name in reversed(older)][:3 - len(history)]


def prune(client: Any, bucket: str, fingerprint: str, *, apply: bool, audit: bool) -> None:
    source = S3Source(client, bucket)
    history = read_history(source)
    objects = inventory(client, bucket)
    retained = retained_releases(history, objects)
    protected = set()
    for release_id in retained:
        release = restore_metadata(source, fingerprint=fingerprint, release_id=release_id)
        entries = {entry.name: entry.stanza for entry in pool_entries(release)}
        if release_id == history[0]:
            verify_remote_pool(client, bucket, entries, objects, audit=audit)
        protected.update(release.indices)
        protected.update(f"pool/{name}" for name in entries)
    if missing := protected.difference(objects):
        raise ValueError(f"retained release references missing objects: {sorted(missing)}")
    print(f"Retaining verified releases: {', '.join(retained)}")
    keys = candidates(set(objects), retained, protected)
    before = sum(item["Size"] for item in objects.values())
    packages = sum(key.startswith("pool/") for key in keys)
    size = sum(objects[key]["Size"] for key in keys)
    print(f"Bucket before: {len(objects)} objects, {before} bytes")
    print(f"{'Delete' if apply else 'Preview'}: {len(keys)} obsolete objects ({packages} packages), {size} bytes")
    if not apply:
        for key in keys:
            print(key)
        return
    for offset in range(0, len(keys), 1000):
        if read_history(source) != history:
            raise ValueError("release history changed; stopping cleanup")
        batch = [{"Key": key} for key in keys[offset:offset + 1000]]
        response = client.delete_objects(Bucket=bucket, Delete={"Objects": batch})
        deleted = {item["Key"] for item in response.get("Deleted", [])}
        if response.get("Errors") or deleted != {item["Key"] for item in batch}:
            raise RuntimeError("storage did not confirm every deletion")
    remaining = inventory(client, bucket) if keys else objects
    if set(keys).intersection(remaining) or protected.difference(remaining) or read_history(source) != history:
        raise RuntimeError("unexpected storage state after cleanup")
    after = sum(item["Size"] for item in remaining.values())
    print(f"Bucket after: {len(remaining)} objects, {after} bytes; reclaimed {(before - after) / 1e9:.3f} GB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    prune(build_s3_client(), os.environ["APT_S3_BUCKET"], os.environ["APT_SIGNING_FINGERPRINT"],
          apply=args.apply, audit=args.audit)
