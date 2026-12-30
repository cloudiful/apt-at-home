"""Assemble deterministic .deb packages from verified upstream binaries."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tarfile
from collections.abc import Mapping
from pathlib import Path

from .archive_tree import TreeInventory
from .catalog import dotnet_channel, dotnet_install_location, max_archive_bytes_for
from .common import require_tool
from .manifest import Manifest, Package, debian_version, effective_debian_revision
from .package_binaries import stage_binaries
from .package_licenses import copyright_text, license_texts_for
from .package_tree import install_tree

# Fixed per-source epoch so identical manifests rebuild byte-identical .debs.
# Matches the static changelog date below (2026-01-01 00:00:00 UTC).
SOURCE_DATE_EPOCH = 1767225600


def check_scripts(deb: Path, hashes: Mapping[str, str], destination: Path | None = None) -> None:
    expected = {"control", *hashes}
    with (
        subprocess.Popen(["dpkg-deb", "--ctrl-tarfile", deb], stdout=subprocess.PIPE) as proc,
        tarfile.open(fileobj=proc.stdout, mode="r|") as archive,
    ):
        for item in archive:
            if item.isdir() and item.name == ".":
                continue
            name = item.name.removeprefix("./")
            if name not in expected or not item.isfile() or item.size > 65536:
                raise ValueError(f"{deb.name}: unexpected control member {name}")
            expected.remove(name)
            if name == "control":
                continue
            body = archive.extractfile(item).read()
            mode = 0o644 if name in ("triggers", "conffiles") else 0o755
            if item.mode != mode or hashlib.sha256(body).hexdigest() != hashes[name]:
                raise ValueError(f"{deb.name}: unreviewed {name} script")
            if destination is not None:
                (destination / name).write_bytes(body)
                (destination / name).chmod(mode)
    if proc.returncode or expected:
        raise ValueError(f"{deb.name}: incomplete control archive")


def debian_control(pkg: Package, arch: str, manifest: Manifest, installed_size_kb: int) -> str:
    relations = (
        ("Depends", pkg.targets[arch].depends),
        ("Conflicts", pkg.conflicts),
        ("Replaces", pkg.replaces),
    )
    relation_fields = "".join(f"{field}: {value}\n" for field, value in relations if value)
    if pkg.targets[arch].bundle_type == "dotnet" and pkg.name != "dotnet":
        relation_fields += f"Provides: apt-at-home-{pkg.name} (= {pkg.version})\n"
    if pkg.name == "ghostty":
        relation_fields += "Provides: x-terminal-emulator\n"
    return (
        f"Package: {pkg.name}\n"
        f"Version: {debian_version(pkg, manifest)}\n"
        f"Section: {manifest.section}\n"
        f"Priority: {manifest.priority}\n"
        f"Architecture: {arch}\n"
        f"Maintainer: {manifest.maintainer}\n"
        f"Installed-Size: {installed_size_kb}\n"
        f"Homepage: {pkg.homepage}\n"
        f"{relation_fields}"
        f"Description: {pkg.description}\n"
        f" Repackaged upstream binary for a private APT repository.\n"
    )


def finalize_package_stage(
    *,
    stage: Path,
    pkg: Package,
    arch: str,
    manifest: Manifest,
    license_bodies: tuple[str, ...],
    keep_executables: bool = False,
) -> None:
    """Write the Debian metadata for a staged tree and normalise it.

    This is the second half of staging, split out so a caller that adds
    payload after `stage_package` can call it again and get a correct
    `Installed-Size`, correct modes, and clamped mtimes over the finished
    tree. It writes the copyright, the changelog, and the control file, so it
    is safe to run more than once.
    """
    debian_dir = stage / "DEBIAN"
    doc_dir = stage / "usr" / "share" / "doc" / pkg.name
    debian_dir.mkdir(parents=True, exist_ok=True)
    doc_dir.mkdir(parents=True, exist_ok=True)

    (doc_dir / "copyright").write_text(
        copyright_text(pkg, *license_bodies), encoding="utf-8"
    )
    (doc_dir / "changelog.Debian").write_text(
        f"{pkg.name} ({debian_version(pkg, manifest)}) stable; urgency=low\n\n"
        f"  * Repackage upstream {pkg.version} {arch} binary.\n\n"
        f" -- {manifest.maintainer}  Thu, 01 Jan 2026 00:00:00 +0000\n",
        encoding="utf-8",
    )
    installed_kb = max(
        1,
        sum(p.stat().st_size for p in stage.rglob("*") if p.is_file() and not p.is_symlink())
        // 1024,
    )
    (debian_dir / "control").write_text(
        debian_control(pkg, arch, manifest, installed_kb), encoding="utf-8"
    )
    _apply_deterministic_modes(stage, keep_executables=keep_executables)
    _clamp_mtimes(stage, SOURCE_DATE_EPOCH)


def _extract_dotnet(archive: Path, root: Path, pkg: Package) -> None:
    if archive.stat().st_size > max_archive_bytes_for(pkg.name):
        raise ValueError("oversized .NET SDK archive")
    seen = set()
    total = 0
    with tarfile.open(archive, "r:gz") as bundle:
        for item in bundle:
            name = item.name.removeprefix("./")
            if (
                name in seen or len(seen) >= 16000 or len(name) > 1024 or name.count("/") > 48
                or item.offset_data > 1100 * 1024 * 1024
                or "\\" in name or not name.isprintable()
                or (name != "." and any(part in ("", ".", "..") for part in name.split("/")))
                or item.type not in (tarfile.DIRTYPE, tarfile.REGTYPE, tarfile.AREGTYPE)
                or item.issparse() or item.size < 0 or item.size > 128 * 1024 * 1024
                or (item.isdir() and item.size) or (name == "." and not item.isdir())
            ):
                raise ValueError(f"invalid .NET SDK archive member: {name!r}")
            seen.add(name)
            total += item.size
            if total > 1024 * 1024 * 1024:
                raise ValueError("oversized .NET SDK payload")
            path = root / name
            if item.isdir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with bundle.extractfile(item) as source, path.open("xb") as dest:
                shutil.copyfileobj(source, dest)
            path.chmod(0o755 if item.mode & 0o111 else 0o644)


def stage_dotnet(pkg: Package, arch: str, manifest: Manifest, archive: Path, stage_root: Path) -> Path:
    channel = dotnet_channel(pkg.name, pkg.version)
    stage = stage_root / f"{pkg.name}_{arch}"
    commands = stage / "usr/bin"
    commands.mkdir(parents=True)
    command = commands / pkg.targets[arch].binary
    if pkg.name == "dotnet":
        command.symlink_to(f"dotnet-{channel}")
        if effective_debian_revision(pkg, manifest) != "-1":
            location = dotnet_install_location(arch)
            registration = stage / Path(location.removeprefix("/"))
            registration.parent.mkdir(parents=True, exist_ok=True)
            registration.write_text(
                f"/usr/lib/apt-at-home/dotnet/{channel}\n", encoding="utf-8"
            )
            debian_dir = stage / "DEBIAN"
            debian_dir.mkdir(parents=True, exist_ok=True)
            (debian_dir / "conffiles").write_text(f"{location}\n", encoding="utf-8")
    else:
        root = stage / "usr/lib/apt-at-home/dotnet" / channel
        _extract_dotnet(archive, root, pkg)
        command.symlink_to(f"../lib/apt-at-home/dotnet/{channel}/dotnet")
        if not command.is_file() or not os.access(command, os.X_OK):
            raise ValueError(f"{pkg.name} has no executable .NET host")
        for required in ("LICENSE.txt", "ThirdPartyNotices.txt", f"sdk/{pkg.version}/dotnet.dll"):
            if not (root / required).is_file():
                raise ValueError(f"{pkg.name} is missing {required}")
    finalize_package_stage(
        stage=stage, pkg=pkg, arch=arch, manifest=manifest,
        license_bodies=license_texts_for(pkg), keep_executables=True,
    )
    return stage


def stage_package(
    *,
    pkg: Package,
    arch: str,
    manifest: Manifest,
    stage_root: Path,
    binary_file: Path | None = None,
    tree: tuple[Path, TreeInventory, tuple[str, ...]] | None = None,
    additional_binary_files: Mapping[str, Path] | None = None,
    license_bodies: tuple[str, ...] | None = None,
) -> Path:
    """Create the staging tree; never executes the upstream binary.

    Exactly one payload is staged: a flat `binary_file`, or a reviewed `tree` as
    (archive, validated inventory, required paths). Additional flat commands are
    supplied only by the reviewed target mapping.
    """
    if (binary_file is None) == (tree is None):
        raise ValueError("stage_package needs exactly one of binary_file or tree")
    target = pkg.targets[arch]
    additional = dict(additional_binary_files or {})
    expected_additional = set(target.additional_binaries.values())
    if (tree is not None and additional) or (
        tree is None and set(additional) != expected_additional
    ):
        raise ValueError(f"{pkg.name} {arch} additional binaries do not match the reviewed target")
    if bool(target.install_tree) != (tree is not None):
        raise ValueError(
            f"{pkg.name} {arch} declares "
            f"{'install_tree' if target.install_tree else 'archive_member'}; "
            "stage it from the matching payload"
        )
    binary_name = target.binary
    stage = stage_root / f"{pkg.name}_{arch}"
    if stage.exists():
        shutil.rmtree(stage)
    usr = stage / "usr"
    bin_dir = usr / "bin"
    if tree is not None:
        archive, inventory, required = tree
        install_tree(archive, inventory, usr, required=required)
    else:
        assert binary_file is not None
        stage_binaries(bin_dir, binary_name, binary_file, additional)
        if pkg.provides_bunx:
            (bin_dir / "bunx").symlink_to("bun")

    bodies = license_texts_for(pkg) if license_bodies is None else license_bodies
    finalize_package_stage(
        stage=stage, pkg=pkg, arch=arch, manifest=manifest,
        license_bodies=bodies, keep_executables=tree is not None,
    )
    return stage


def _apply_deterministic_modes(stage: Path, *, keep_executables: bool) -> None:
    """Root-owned layout: dirs 0755; docs and control 0644.

    A flat binary is always 0755. A tree keeps the executable bit its validated
    archive member declared (`bin/nvim`, `less.sh`), so the policy is not
    flattened to one mode for the whole package.

    A symlink is never followed: chmod-ing or stat-ing through it would rewrite
    the target's mode rather than the link's own entry.
    """
    for directory in sorted(p for p in stage.rglob("*") if p.is_dir() and not p.is_symlink()):
        directory.chmod(0o755)
    stage.chmod(0o755)
    for path in sorted(stage.rglob("*")):
        if path.is_symlink():
            continue
        relative = path.relative_to(stage).as_posix()
        if not path.is_file():
            continue
        if relative == "DEBIAN/control" or relative.startswith("usr/share/doc/"):
            path.chmod(0o644)
        elif relative.startswith("usr/bin/"):
            path.chmod(0o755)
        elif keep_executables and path.stat().st_mode & 0o100:
            path.chmod(0o755)
        else:
            path.chmod(0o644)


def _clamp_mtimes(stage: Path, epoch: int) -> None:
    for path in list(stage.rglob("*")) + [stage]:
        os.utime(path, (epoch, epoch), follow_symlinks=False)


def build_deb(stage: Path, output_deb: Path) -> None:
    require_tool("dpkg-deb")
    output_deb.parent.mkdir(parents=True, exist_ok=True)
    # Guard the immutable contract: never silently replace different bytes.
    env = dict(os.environ)
    env["SOURCE_DATE_EPOCH"] = str(SOURCE_DATE_EPOCH)
    proc = subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--uniform-compression", "-Zxz",
         "--build", str(stage), str(output_deb)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"dpkg-deb failed: {proc.stderr.strip() or proc.stdout.strip()}")
