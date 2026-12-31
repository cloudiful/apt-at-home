"""Verify a built repository tree: hashes, completeness, and signatures."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .catalog import check_known_names
from .common import sha256_file, sha512_file
from .fingerprint import check_key_matches_pin
from .manifest import expected_debs, expected_debs_for_arch
from .metadata import ARCHES, COMPONENT, SUITE
from .package_index import Stanza, check_arch_packages
from .release_hashes import parse_release_hashes
from .release_manifest import MANIFEST_NAME, check_binding, validated_document
from .sign import IsolatedHomedir, import_key, verify_clearsign, verify_detached


def verify_tree(
    output_root: Path,
    *,
    key_file: Path | None = None,
    expected_fingerprint: str | None = None,
    reused: dict[str, Stanza] | None = None,
    for_publish: bool = False,
) -> list[str]:
    """Verify the current release tree; returns human-readable findings."""
    findings: list[str] = []
    pointer = output_root / "current.json"
    if not pointer.exists():
        raise ValueError("current.json is missing; run build first")
    try:
        release_id = json.loads(pointer.read_text(encoding="utf-8"))["release"]
    except Exception as exc:
        raise ValueError(f"current.json is invalid: {exc}") from exc
    if not isinstance(release_id, str) or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$", release_id):
        raise ValueError(f"invalid release id in current.json: {release_id!r}")

    dists = output_root / "releases" / release_id / "dists" / SUITE
    release_file = dists / "Release"
    inrelease = dists / "InRelease"
    detached = dists / "Release.gpg"
    for required in (release_file, inrelease, detached):
        if not required.exists():
            raise ValueError(f"missing required metadata file: {required.relative_to(output_root)}")
    findings.append(f"release {release_id} metadata present")

    release_text = release_file.read_text(encoding="utf-8")
    for token in ("Origin:", f"Suite: {SUITE}", f"Codename: {SUITE}",
                  f"Architectures: {' '.join(ARCHES)}", f"Components: {COMPONENT}",
                  "Acquire-By-Hash: yes"):
        if token not in release_text:
            raise ValueError(f"Release missing required field: {token}")
    if "Valid-Until" in release_text:
        raise ValueError("Release must not carry Valid-Until (deliberate personal-repo tradeoff)")
    findings.append("Release header fields valid")

    # Every release must bind the exact baseline manifest it was built from;
    # an absent, partial, missing, or tampered binding fails here. That bound
    # manifest, not the pool on disk, is what decides what the release contains.
    artifact = output_root / "releases" / release_id / MANIFEST_NAME
    check_binding(release_text=release_text, manifest_path=artifact)
    findings.append("Release binds a matching baseline manifest")
    _, bound = validated_document(artifact)
    if for_publish:
        check_known_names([pkg.name for pkg in bound.packages])

    sections = parse_release_hashes(release_text)
    sha256_entries = sections["SHA256"]
    sha512_entries = sections["SHA512"]
    if not sha256_entries or not sha512_entries:
        raise ValueError("Release must carry SHA256 and SHA512 sections")

    # Every entry must reference a local Packages file and match its bytes.
    for rel, (digest, size) in sorted(sha256_entries.items()):
        if "Packages" not in rel:
            raise ValueError(f"Release SHA256 entry must reference Packages files, got: {rel}")
        alt = dists / rel
        candidate = output_root / "releases" / release_id / rel
        target = alt if alt.exists() else candidate
        if not target.exists():
            raise ValueError(f"Release references missing file: {rel}")
        if target.stat().st_size != size:
            raise ValueError(f"size mismatch for {rel}")
        if sha256_file(target) != digest:
            raise ValueError(f"SHA256 mismatch for {rel}")
        other = sha512_entries.get(rel)
        if other is None:
            raise ValueError(f"SHA512 entry missing for {rel}")
        if sha512_file(target) != other[0]:
            raise ValueError(f"SHA512 mismatch for {rel}")
    findings.append(f"verified {len(sha256_entries)} hashed metadata files")

    # The flat pool must be exactly what the bound manifest declares, so neither
    # a missing nor an extra .deb can ride along in a release.
    expected_pool = expected_debs(bound)
    pool_files = {p.name for p in (output_root / "pool").glob("*.deb")}
    if reused:
        if pool_files.intersection(reused):
            raise ValueError("a reused package also exists in the local pool")
        pool_files.update(reused)
    if pool_files != expected_pool:
        missing = sorted(expected_pool - pool_files)
        extra = sorted(pool_files - expected_pool)
        detail = ", ".join(
            part
            for part in (
                f"missing {', '.join(missing)}" if missing else "",
                f"unexpected {', '.join(extra)}" if extra else "",
            )
            if part
        )
        raise ValueError(f"pool does not match the bound manifest: {detail}")
    for arch in ARCHES:
        packages_path = dists / COMPONENT / f"binary-{arch}" / "Packages"
        if not packages_path.exists():
            raise ValueError(f"missing Packages for {arch}")
        count = check_arch_packages(
            packages_path.read_text(encoding="utf-8"),
            arch=arch,
            output_root=output_root,
            expected_filenames=expected_debs_for_arch(bound, arch),
            reused=reused,
        )
        findings.append(f"Packages for {arch} lists all {count} pool packages")

    # By-hash indices must match the served Packages bytes.
    for arch in ARCHES:
        for name in ("Packages", "Packages.gz"):
            served = dists / COMPONENT / f"binary-{arch}" / name
            digest = sha256_file(served)
            indexed = output_root / "indices" / arch / "SHA256" / digest
            if not indexed.exists():
                raise ValueError(f"missing by-hash index for {arch} {name}: {digest}")
            if indexed.read_bytes() != served.read_bytes():
                raise ValueError(f"by-hash content mismatch for {arch} {name}")
    findings.append("by-hash indices match served metadata")

    # Signature verification uses an isolated homedir only.
    key_source = key_file or (output_root / "key.asc")
    if not key_source.exists():
        raise ValueError(f"signing key not found: {key_source}")
    if expected_fingerprint is not None:
        # Full primary pin required in production; local ephemeral builds pass
        # None and skip this gate. A wrong, malformed, or subkey-only value
        # fails here before any trust is placed in the signatures.
        check_key_matches_pin(key_file=key_source, expected=expected_fingerprint)
        findings.append("signing key matches trusted primary fingerprint")
    with IsolatedHomedir() as home:
        import_key(home, key_source)
        verify_detached(release_file=release_file, signature=detached, homedir=home)
        verify_clearsign(inrelease=inrelease, homedir=home)
    findings.append("InRelease and Release.gpg signatures valid")
    return findings
