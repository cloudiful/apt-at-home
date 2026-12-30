"""Static checks of built `.deb` payloads: control fields, installed paths, and ELF machine.

Nothing here executes an upstream binary. Every check reads the package through
`dpkg-deb` or the ELF header, and the copyright check additionally reads the
package's exact-version notice texts from their reviewed canonical upstream
URLs, so a pool can be verified on any host.
"""

from __future__ import annotations

import struct
import subprocess
from pathlib import Path

from .catalog import binary_name, depends_for, dotnet_channel, dotnet_install_location
from .manifest import Manifest, Package, deb_filename, debian_version
from .package_licenses import copyright_text, license_texts_for
from .smoke_commands import binaries_for_target

# ELF e_machine values for the two published architectures.
ELF_MACHINE = {"amd64": "x86-64", "arm64": "aarch64"}
_EM_X86_64 = 62
_EM_AARCH64 = 183
# One binary is a single executable, so a fixture-sized ceiling is plenty.
MAX_BINARY_BYTES = 512 * 1024 * 1024


class SmokeError(RuntimeError):
    """A built or installed package does not match its manifest declaration."""


def elf_machine(path: Path) -> str:
    """Return the ELF machine name of a binary without executing it."""
    with path.open("rb") as stream:
        header = stream.read(20)
    return elf_header_machine(header, path)


def elf_header_machine(header: bytes, path: Path) -> str:
    if len(header) < 20 or header[:4] != b"\x7fELF":
        raise SmokeError(f"{path} is not an ELF binary")
    little_endian = header[5] == 1
    code = struct.unpack("<H" if little_endian else ">H", header[18:20])[0]
    names = {value: name for name, value in (
        ("x86-64", _EM_X86_64), ("aarch64", _EM_AARCH64)
    )}
    if code not in names:
        raise SmokeError(f"{path} targets an unsupported machine: e_machine {code}")
    return names[code]


def control_fields(deb: Path) -> dict[str, str]:
    """Read one `.deb`'s control fields through dpkg-deb, never by unpacking."""
    proc = subprocess.run(
        ["dpkg-deb", "-f", str(deb)], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if proc.returncode != 0:
        raise SmokeError(f"dpkg-deb -f {deb.name} failed: {proc.stderr.strip()}")
    fields: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            fields.setdefault(key.strip(), value.strip())
    return fields


def expected_binary(pkg: Package) -> str:
    """The installed file name must agree with the recipe, not only the manifest."""
    declared = {pkg.targets[arch].binary for arch in pkg.targets}
    expected = binary_name(pkg.name)
    if declared != {expected}:
        raise SmokeError(
            f"{pkg.name} installs {sorted(declared)}, the reviewed recipe expects {expected}"
        )
    return expected


def check_package(pkg: Package, arch: str, *, manifest: Manifest, pool: Path) -> list[str]:
    """Check one declared package of one architecture; returns human findings."""
    deb = pool / deb_filename(pkg, arch, manifest)
    if not deb.is_file():
        raise SmokeError(f"pool is missing {deb.name}")
    fields = control_fields(deb)
    expected_fields = {
        "Package": pkg.name,
        "Version": debian_version(pkg, manifest),
        "Architecture": arch,
    }
    for key, value in expected_fields.items():
        if fields.get(key) != value:
            raise SmokeError(
                f"{deb.name} declares {key}: {fields.get(key)!r}, expected {value!r}"
            )
    declared_depends = depends_for(pkg.name, arch, pkg.version)
    if fields.get("Depends", "") != declared_depends:
        raise SmokeError(
            f"{deb.name} declares Depends: {fields.get('Depends', '')!r}, "
            f"expected {declared_depends!r}"
        )

    expected_binary(pkg)
    if pkg.targets[arch].bundle_type == "dotnet":
        provides = "" if pkg.name == "dotnet" else f"apt-at-home-{pkg.name} (= {pkg.version})"
        if (fields.get("Provides", ""), fields.get("Conflicts", ""), fields.get("Replaces", "")) != (
            provides, pkg.conflicts, ""
        ):
            raise SmokeError(f"{deb.name}: unexpected .NET relations")
        return [f"{deb.name}: verified .NET package relations"]
    binaries = binaries_for_target(pkg.targets[arch])
    listing = subprocess.run(
        ["dpkg-deb", "-c", str(deb)], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if listing.returncode != 0:
        raise SmokeError(f"dpkg-deb -c {deb.name} failed: {listing.stderr.strip()}")
    installed = {
        line.split()[-1]
        for line in listing.stdout.splitlines()
        if line.split()
        and line.split()[-1].startswith("./usr/bin/")
        and not line.split()[-1].endswith("/")
    }
    expected_installed = {f"./usr/bin/{binary}" for binary in binaries}
    if pkg.provides_bunx:
        links = [line.split()[-3:] for line in listing.stdout.splitlines() if line.startswith("l")]
        if links != [["./usr/bin/bunx", "->", "bun"]]:
            raise SmokeError(f"{deb.name} must provide /usr/bin/bunx -> bun")
        binaries = (*binaries, "bunx")
    if installed != expected_installed:
        raise SmokeError(
            f"{deb.name} installs {sorted(installed)}, expected "
            f"{sorted(expected_installed)}"
        )
    return [
        f"{deb.name}: {expected_fields['Package']} {expected_fields['Version']} {arch} "
        f"installs {', '.join('/usr/bin/' + binary for binary in binaries)}"
    ]


def check_dotnet(pkg: Package, arch: str, prefix: Path, *, installed: bool = False) -> list[str]:
    channel = dotnet_channel(pkg.name, pkg.version)
    command = prefix / "usr/bin" / expected_binary(pkg)
    sdk = prefix / "usr/lib/apt-at-home/dotnet" / channel
    private = f"../lib/apt-at-home/dotnet/{channel}/dotnet"
    default = pkg.name == "dotnet"
    target = f"dotnet-{channel}" if default else private
    if not command.is_symlink() or str(command.readlink()) != target:
        raise SmokeError(f"{command} must link to {target}")
    location = dotnet_install_location(arch)
    other_location = dotnet_install_location("arm64" if arch == "amd64" else "amd64")
    registration = prefix / Path(location.removeprefix("/"))
    other_registration = prefix / Path(other_location.removeprefix("/"))
    expected_registration = f"/usr/lib/apt-at-home/dotnet/{channel}\n".encode()
    registered = default and pkg.debian_revision not in ("", "-1")
    if not installed:
        docs = prefix / "usr/share/doc" / pkg.name
        for path in prefix.rglob("*"):
            if path == command or (path.is_dir() and not path.is_symlink()):
                continue
            if path.is_symlink() or not path.is_file() or not (
                path.parent == docs
                or (not default and path.is_relative_to(sdk))
                or (registered and path == registration)
            ):
                raise SmokeError(f"unexpected .NET package file: {path}")
    if registered:
        if registration.is_symlink() or not registration.is_file():
            raise SmokeError(f"missing .NET install location registration: {registration}")
        if registration.stat().st_mode & 0o777 != 0o644:
            raise SmokeError(
                f".NET install location registration has unexpected mode: {registration}"
            )
        if registration.read_bytes() != expected_registration:
            raise SmokeError(
                f".NET install location registration does not match "
                f"{expected_registration!r}: {registration}"
            )
        if other_registration.is_symlink() or other_registration.exists():
            raise SmokeError(
                f"unexpected .NET install location registration for another "
                f"architecture: {other_registration}"
            )
    elif not installed and (
        registration.is_symlink() or registration.exists()
        or other_registration.is_symlink() or other_registration.exists()
    ):
        raise SmokeError(
            f"{pkg.name} must not ship an install location registration"
        )
    if installed and prefix == Path("/"):
        proc = subprocess.run(
            ["dpkg-query", "-W", "-f=${Conffiles}", pkg.name], text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        if proc.returncode != 0:
            raise SmokeError(f"dpkg-query for {pkg.name} failed: {proc.stderr.strip()}")
        declared = {
            line.split()[0] for line in proc.stdout.splitlines() if line.split()
        }
        if registered and location not in declared:
            raise SmokeError(f"{pkg.name} does not declare {location} as a conffile")
        if not registered and location in declared:
            raise SmokeError(f"{pkg.name} must not declare {location} as a conffile")
    if default:
        if installed:
            versioned = command.parent / target
            if not versioned.is_symlink() or str(versioned.readlink()) != private:
                raise SmokeError(f"unexpected .NET SDK link: {versioned}")
            check_elf(pkg, arch, command)
    else:
        for relative in ("LICENSE.txt", "ThirdPartyNotices.txt", f"sdk/{pkg.version}/dotnet.dll"):
            path = sdk / relative
            if not path.is_file() or not path.stat().st_size:
                raise SmokeError(f"missing .NET SDK file: {path}")
        if not (sdk / "dotnet").stat().st_mode & 0o111:
            raise SmokeError("non-executable .NET host")
        check_elf(pkg, arch, sdk / "dotnet")
        for pattern in ("host/fxr/*/libhostfxr.so", "shared/Microsoft.NETCore.App/*/libcoreclr.so"):
            paths = list(sdk.glob(pattern))
            if len(paths) != 1 or not paths[0].parent.name.startswith(channel + "."):
                raise SmokeError(f"missing or ambiguous .NET runtime: {pattern}")
            check_elf(pkg, arch, paths[0])
    return [f"{pkg.name} {arch}: verified {command.name} -> {target}"]


def check_copyright(pkg: Package, package_root: Path) -> None:
    """Require the packaged copyright file to carry every exact-version notice text."""
    path = package_root / "usr" / "share" / "doc" / pkg.name / "copyright"
    if not path.is_file():
        raise SmokeError(f"{pkg.name} package is missing its Debian copyright file")
    expected = copyright_text(pkg, *license_texts_for(pkg))
    if path.read_text(encoding="utf-8") != expected:
        raise SmokeError(f"{pkg.name} Debian copyright does not match reviewed license texts")


def check_elf(pkg: Package, arch: str, binary: Path) -> None:
    """Require a binary to be a real ELF file for the given architecture."""
    if not binary.is_file():
        raise SmokeError(f"{binary} is missing from the installed package")
    if binary.stat().st_size > MAX_BINARY_BYTES:
        raise SmokeError(f"{binary} is implausibly large: {binary.stat().st_size} bytes")
    machine = elf_machine(binary)
    if machine != ELF_MACHINE[arch]:
        raise SmokeError(f"{binary} is {machine}, expected {ELF_MACHINE[arch]}")
