"""Resolve exact-version upstream notice texts and render Debian copyright metadata."""

from __future__ import annotations

import re
from pathlib import Path

from .catalog import extra_license_paths_for
from .license_sources import license_urls_for_version, resolve_license_sources
from .manifest import Package

_LICENSE_CACHE: dict[str, bytes] = {}


def license_texts_for(pkg: Package) -> tuple[str, ...]:
    """Fetch the primary and supplemental notice texts of this exact version.

    The text comes from the package's reviewed canonical URLs for its pinned
    version and is bounded by the shared license ceiling, so a rebuilt `.deb`
    ships the notice of its own upstream release instead of whatever baseline
    happened to be vendored when the recipe was first reviewed.
    """
    extras = extra_license_paths_for(pkg.name)
    if len(extras) != len(pkg.extra_license_urls):
        raise ValueError(f"{pkg.name} is missing reviewed extra license provenance")
    expected_urls = license_urls_for_version(pkg.name, pkg.version)
    if (pkg.license_url, *pkg.extra_license_urls) != expected_urls:
        raise ValueError(
            f"{pkg.name} {pkg.version} license sources are not the reviewed "
            "canonical ones"
        )
    from .upstream import UrllibClient

    sources = resolve_license_sources(
        UrllibClient(), pkg.name, pkg.version, cache=_LICENSE_CACHE
    )
    return sources.texts


def copyright_text(pkg: Package, license_body: str, *extra_license_bodies: str) -> str:
    bodies = "\n\n".join(
        body.rstrip() for body in (license_body, *extra_license_bodies)
    )
    source = pkg.homepage
    if pkg.name == "bw-cli":
        tag = f"cli-v{pkg.version}"
        source = (
            f"https://github.com/bitwarden/clients/archive/refs/tags/{tag}.tar.gz\n"
            f" Build: https://github.com/bitwarden/clients/blob/{tag}/.github/workflows/build-cli.yml\n"
            "Comment: Unofficial repack of the unmodified OSS build only.\n"
            " Bitwarden is a registered trademark of Bitwarden, Inc.\n"
            " This package is not endorsed by Bitwarden, Inc."
        )
    return (
        "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
        f"Upstream-Name: {pkg.name}\n"
        f"Upstream-Contact: {pkg.homepage}\n"
        f"Source: {source}\n"
        "\n"
        "Files: *\n"
        f"Copyright: {pkg.copyright}\n"
        f"License: {pkg.license}\n"
        f"{bodies}\n"
    )


def pi_source_document(version: str) -> str:
    """Render the Pi source pointer against its exact bundle version."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"invalid Pi version: {version!r}")
    template = (
        Path(__file__).resolve().parent.parent / "packaging" / "licenses"
        / "pi" / "README.source"
    ).read_text(encoding="utf-8")
    try:
        return template.format(version=version, tag=f"v{version}")
    except (KeyError, ValueError) as exc:
        raise ValueError(f"invalid Pi README.source template: {exc}") from None


def kandev_source_document(version: str, commit: str) -> str:
    """Render the Kandev source pointer against its exact bundle version."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"invalid Kandev version: {version!r}")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("invalid Kandev bundle commit")
    template = (
        Path(__file__).resolve().parent.parent / "packaging" / "licenses"
        / "kandev" / "README.source"
    ).read_text(encoding="utf-8")
    try:
        return template.format(version=version, tag=f"v{version}", commit=commit)
    except (KeyError, ValueError) as exc:
        raise ValueError(f"invalid Kandev README.source template: {exc}") from None
