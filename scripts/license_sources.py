"""Resolve the reviewed license texts of one exact upstream version.

The vendored copies under `packaging/licenses` stay the reviewed comparison
baseline. Every consumer that needs the text a release actually ships -
discovery, the package builders, and the copyright smoke - reads it through
the same bounded resolver here, so a new tag's notice texts reach a newly built
`.deb` without any manual baseline refresh. A byte difference from the baseline
is a warning that the tagged text is used and that the reviewed SPDX
classification may need a manual review; a structural mismatch or a failed
fetch stays an error.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .catalog import (
    canonical_license_source_for,
    canonical_source_for,
    extra_license_paths_for,
    license_path_for,
    tag_for,
)
from .upstream_assets import license_url

MAX_LICENSE_BYTES = 1024 * 1024


class LicenseClient(Protocol):
    def get_bytes(self, url: str, *, max_bytes: int) -> bytes: ...


@dataclass(frozen=True)
class LicenseSources:
    """One exact version's notice texts with their canonical reviewed URLs."""

    urls: tuple[str, ...]
    texts: tuple[str, ...]


def vendor_license_sources(package_name: str) -> dict[str, bytes]:
    """Read the package's primary and recipe-named license texts by source name."""
    root = Path(__file__).resolve().parent.parent / "packaging" / "licenses" / package_name
    primary = license_path_for(package_name)
    paths = (primary, *extra_license_paths_for(package_name))
    return {
        source: (root / ("LICENSE.txt" if index == 0 else source)).read_bytes()
        for index, source in enumerate(paths)
    }


def license_urls_for_version(package_name: str, version: str) -> tuple[str, ...]:
    """Return one exact version's primary and supplemental license URLs."""
    paths = (license_path_for(package_name), *extra_license_paths_for(package_name))
    _source, repo = canonical_source_for(package_name, version)
    source = canonical_license_source_for(package_name, version)
    tag = tag_for(package_name, version)
    return tuple(license_url(repo, tag, path, source=source) for path in paths)


def _label(path: str, primary: str) -> str:
    return "license" if path == primary else f"supplemental license {path}"


def _decode(payload: bytes, *, package_name: str, path: str, version: str) -> str:
    """Decode one notice text, never fabricating replacement bytes."""
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(
            f"{package_name} {_label(path, license_path_for(package_name))} text "
            f"in {version} is not valid UTF-8"
        ) from None


def resolve_license_sources(
    client: LicenseClient,
    package_name: str,
    version: str,
    *,
    vendored: Mapping[str, bytes] | None = None,
    cache: MutableMapping[str, bytes] | None = None,
) -> LicenseSources:
    """Fetch one exact version's reviewed notice texts.

    The URLs are the package's canonical exact-version license sources, so no
    caller can point the resolver at another origin or path. A text whose bytes
    differ from the vendored baseline is still returned, after a bounded
    warning that the tagged text is used and that the reviewed classification
    may need a manual reclassification. `cache` optionally keeps the fetched
    bytes per exact URL for one process, and is never persisted.
    """
    paths = (license_path_for(package_name), *extra_license_paths_for(package_name))
    local = dict(vendored if vendored is not None else vendor_license_sources(package_name))
    if set(local) != set(paths):
        raise ValueError(
            f"{package_name} vendored license files do not match the reviewed source list"
        )
    urls = license_urls_for_version(package_name, version)
    if len(urls) != len(paths):
        raise ValueError(
            f"{package_name} license sources do not match the reviewed source list"
        )
    texts: list[str] = []
    for path, url in zip(paths, urls, strict=True):
        remote = cache.get(url) if cache is not None else None
        if remote is None:
            remote = client.get_bytes(url, max_bytes=MAX_LICENSE_BYTES)
            if cache is not None:
                cache[url] = remote
        if remote != local[path]:
            print(
                f"warning: {package_name} "
                f"{_label(path, paths[0])} text for {version} differs from the "
                "reviewed baseline; using the tagged text, and the reviewed SPDX "
                "classification may need a manual reclassification",
                file=sys.stderr,
            )
        texts.append(
            _decode(remote, package_name=package_name, path=path, version=version)
        )
    return LicenseSources(urls=urls, texts=tuple(texts))


def check_license_sources(
    client: LicenseClient,
    package_name: str,
    version: str,
    *,
    vendored: Mapping[str, bytes] | None = None,
) -> tuple[str, tuple[str, ...]]:
    """Resolve one exact version's notices and return primary/extra source URLs."""
    sources = resolve_license_sources(
        client, package_name, version, vendored=vendored
    )
    return sources.urls[0], sources.urls[1:]
