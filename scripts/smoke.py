"""Manifest-driven package checks for the native smoke jobs.

CI must not hard-code how many packages exist or which ones they are: the
manifest is the inventory. This CLI derives every expectation from a manifest
document, so a package added to the catalog needs no workflow edit.

Three modes, all read-only with respect to the repository:

- ``--count`` prints how many ``.deb`` files that manifest declares.
- ``--pool DIR`` checks each declared package in a built pool (static checks in
  `smoke_package`). No upstream binary is executed.
- ``--installed`` runs the already-installed binaries of one architecture with
  their reviewed native check (`smoke_runtime`) and requires exit status 0. Only
  a native runner of the matching architecture may use it. Packages without a
  target for that architecture are skipped.
- ``--upgraded`` checks the dpkg state after an APT upgrade (`smoke_upgrade`).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from .artcraft_package import check_artcraft_deb
from .catalog import dotnet_install_location
from .common import require_tool, sha256_bytes, sha256_file
from .manifest import (
    Manifest,
    Package,
    deb_filename,
    effective_debian_revision,
    expected_debs,
    load_manifest,
)
from .recipes import ARTCRAFT_RECIPES
from .deb import check_scripts
from .ghostty_package import check_ghostty, SCRIPT_HASHES
from .prompt_ferry_package import UNIT, UNIT_SHA256, SCRIPTS
from .opencode_desktop import check_desktop, CONTROL_HASHES
from .smoke_package import (
    ELF_MACHINE,
    MAX_BINARY_BYTES,
    SmokeError,
    check_copyright,
    check_dotnet,
    check_elf,
    check_package,
    control_fields,
    elf_machine,
)
from .smoke_commands import binaries_for_target
from .smoke_runtime import run_installed
from .kandev_bundle import BUNDLE_TYPE as KANDEV_BUNDLE_TYPE
from .kandev_smoke import check_bundle_payload as check_kandev_bundle_payload
from .pi_bundle import BUNDLE_TYPE as PI_BUNDLE_TYPE
from .pi_smoke import check_bundle_payload as check_pi_bundle_payload
from .smoke_tree import check_relations, check_tree_payload
from .smoke_upgrade import check_upgraded_state
from .woodpecker_package import (
    check_legacy_pool_package as check_legacy_woodpecker_package,
    check_pool_package as check_woodpecker_package,
    is_woodpecker,
)
from .manifest import is_legacy_package

__all__ = [
    "ELF_MACHINE",
    "MAX_BINARY_BYTES",
    "SmokeError",
    "check_elf",
    "check_package",
    "check_pool",
    "control_fields",
    "elf_machine",
    "main",
    "run_installed",
]


def _extract(deb: Path, destination: Path) -> Path:
    """Unpack one package into a scratch directory and return its root."""
    proc = subprocess.run(
        ["dpkg-deb", "-x", str(deb), str(destination)], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if proc.returncode != 0:
        raise SmokeError(f"dpkg-deb -x {deb.name} failed: {proc.stderr.strip()}")
    return destination


def check_bundle_payload(pkg: Package, arch: str, package_root: Path) -> list[str]:
    """Dispatch one installed bundle payload to its own reviewed checker."""
    bundle_type = pkg.targets[arch].bundle_type
    if bundle_type == "dotnet":
        return check_dotnet(pkg, arch, package_root)
    if bundle_type == KANDEV_BUNDLE_TYPE:
        return check_kandev_bundle_payload(pkg, arch, package_root)
    if bundle_type == PI_BUNDLE_TYPE:
        return check_pi_bundle_payload(pkg, arch, package_root)
    raise SmokeError(f"{pkg.name} {arch} declares an unsupported bundle type: {bundle_type!r}")


def check_pool(manifest: Manifest, pool: Path, arches: tuple[str, ...]) -> list[str]:
    """Check every declared package target in a built pool."""
    findings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="apt-smoke-") as scratch:
        for arch in arches:
            for pkg in sorted(manifest.packages, key=lambda p: p.name):
                if arch not in pkg.targets:
                    continue
                deb = pool / deb_filename(pkg, arch, manifest)
                if not deb.is_file():
                    raise SmokeError(f"pool is missing {deb.name}")
                if pkg.name in ARTCRAFT_RECIPES and pkg.name != "art-craft":
                    if sha256_file(deb) != pkg.targets[arch].sha256:
                        raise SmokeError(f"{deb.name}: upstream digest mismatch")
                    check_artcraft_deb(pkg, arch, manifest, deb)
                    findings.append(f"{deb.name}: verified official desktop package")
                    continue
                extracted = _extract(deb, Path(scratch) / f"{pkg.name}-{arch}")
                if is_woodpecker(pkg.name):
                    checker = (
                        check_legacy_woodpecker_package
                        if is_legacy_package(pkg, manifest)
                        else check_woodpecker_package
                    )
                    findings.extend(
                        checker(
                            package=pkg, arch=arch, manifest=manifest,
                            deb=deb, root=extracted,
                        )
                    )
                    continue
                findings.extend(check_package(pkg, arch, manifest=manifest, pool=pool))
                check_copyright(pkg, extracted)
                if pkg.targets[arch].bundle_type == "dotnet":
                    hashes = {}
                    if pkg.name == "dotnet" and effective_debian_revision(pkg, manifest) != "-1":
                        hashes = {
                            "conffiles": sha256_bytes(
                                f"{dotnet_install_location(arch)}\n".encode()
                            )
                        }
                    check_scripts(deb, hashes)
                if pkg.name == "ghostty":
                    check_scripts(deb, SCRIPT_HASHES)
                    check_ghostty(pkg, arch, extracted)
                if pkg.name == "opencode-desktop":
                    check_scripts(deb, CONTROL_HASHES)
                    check_desktop(pkg, arch, extracted)
                if pkg.name == "prompt-ferry":
                    check_scripts(deb, SCRIPTS)
                    if sha256_file(extracted / UNIT) != UNIT_SHA256:
                        raise SmokeError(f"{deb.name}: systemd service mismatch")
                if pkg.targets[arch].bundle_type:
                    findings.extend(check_bundle_payload(pkg, arch, extracted))
                else:
                    for binary in binaries_for_target(pkg.targets[arch]):
                        check_elf(pkg, arch, extracted / "usr" / "bin" / binary)
                        findings.append(f"{pkg.name} {arch}: /usr/bin/{binary} is {ELF_MACHINE[arch]}")
                if pkg.targets[arch].install_tree:
                    deb = pool / deb_filename(pkg, arch, manifest)
                    check_relations(pkg, control_fields(deb))
                    findings.extend(
                        f"{pkg.name} {arch}: {line}"
                        for line in check_tree_payload(pkg, arch, extracted / "usr")
                    )
    return findings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.smoke",
        description="Manifest-driven package count, metadata, and native smoke checks.",
    )
    parser.add_argument("--manifest", required=True, help="manifest document to check against")
    modes = parser.add_argument_group("modes (choose one)")
    modes.add_argument("--count", action="store_true", help="print the expected .deb count")
    modes.add_argument("--pool", metavar="DIR", help="check the .deb files in this pool")
    modes.add_argument(
        "--installed", action="store_true",
        help="run the installed binaries for this architecture and require exit 0",
    )
    modes.add_argument(
        "--upgraded", action="store_true",
        help="check the APT-upgraded machine state: packaged neovim, distro runtime removed",
    )
    parser.add_argument(
        "--arch", default="amd64", choices=sorted(ELF_MACHINE),
        help="architecture for --installed (default: amd64)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        manifest = load_manifest(Path(args.manifest))
        if args.count:
            print(len(expected_debs(manifest)))
            return 0
        if args.pool:
            require_tool("dpkg-deb")
            for line in check_pool(manifest, Path(args.pool), tuple(sorted(ELF_MACHINE))):
                print(f"ok: {line}")
            return 0
        if args.installed:
            for line in run_installed(manifest, args.arch):
                print(f"ok: {line}")
            return 0
        if args.upgraded:
            for line in check_upgraded_state(manifest):
                print(f"ok: {line}")
            return 0
    except (SmokeError, ValueError, OSError) as exc:
        print(f"smoke failed: {exc}", file=sys.stderr)
        return 1
    print("choose one of --count, --pool, or --installed", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
