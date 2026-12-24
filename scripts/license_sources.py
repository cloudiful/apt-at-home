"""Resolve the reviewed license texts of one exact upstream version."""

from __future__ import annotations

from collections.abc import MutableMapping
from dataclasses import dataclass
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


def license_urls_for_version(package_name: str, version: str) -> tuple[str, ...]:
    """Return one exact version's primary and supplemental license URLs."""
    paths = (license_path_for(package_name), *extra_license_paths_for(package_name))
    _source, repo = canonical_source_for(package_name, version)
    source = canonical_license_source_for(package_name, version)
    tag = tag_for(package_name, version)
    if package_name == "ghostty":
        repo, tag = "ghostty-org/ghostty", "v" + version.partition("+")[0]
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
    cache: MutableMapping[str, bytes] | None = None,
) -> LicenseSources:
    """Fetch one exact version's reviewed notice texts."""
    paths = (license_path_for(package_name), *extra_license_paths_for(package_name))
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
        texts.append(
            _decode(remote, package_name=package_name, path=path, version=version)
        )
    return LicenseSources(urls=urls, texts=tuple(texts))
