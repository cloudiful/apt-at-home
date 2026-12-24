from __future__ import annotations

import re
import shutil
import subprocess
import tarfile
from pathlib import Path

from .common import sha256_file
from .deb import check_scripts, finalize_package_stage
from .manifest import Manifest, Package
from .package_licenses import license_texts_for
from .smoke_package import check_elf, control_fields

CONTROL_HASHES = {
    "postinst": "98abc18a624350e8c1ac0f387379b3ac0266714029ee48f034958cf321083b29",
    "postrm": "78f71c7100f8adc7b9e4d21d1524a563b4a0cc862812b25d04d77b6fc24a13e3",
    "triggers": "43ef2105b9e4327df4e033c8a0138d35fccb1e5ba21dcbf52d158898047fa170",
}
PROFILE = "usr/share/opencode/apparmor-profile"
CLI = "usr/share/opencode/opencode-cli"
LINK = "opt/OpenCode/ai.opencode"
LAUNCHERS = {"usr/share/applications/ai.opencode.desktop.desktop", "usr/share/applications/opencode-desktop.desktop"}
ICONS = {f"usr/share/icons/hicolor/{n}x{n}/apps/opencode.png" for n in (16, 22, 24, 32, 48, 64, 128, 256, 512)}
ICON_ALIASES = {
    Path(icon).with_name(f"{Path(launcher).stem}.png")
    for icon in ICONS for launcher in LAUNCHERS
}
DOCS = {"usr/share/doc/opencode/LICENSE", "usr/share/doc/opencode/THIRD_PARTY_NOTICES.md"}


def check_desktop(pkg: Package, arch: str, root: Path) -> None:
    check_elf(pkg, arch, root / CLI)
    if not (root / CLI).stat().st_mode & 0o111 or (root / f"{CLI}.version").read_text().strip() != pkg.version:
        raise ValueError("unexpected bundled OpenCode CLI version")
    if sha256_file(root / PROFILE) != "9989092e81835215a7bb9ed1a000c7e634869a8498504f8e8e39b636101d8027":
        raise ValueError("unreviewed OpenCode AppArmor profile")
    if (root / LINK).readlink() != Path("../../usr/bin/opencode-desktop"):
        raise ValueError("invalid OpenCode relaunch link")
    for path in LAUNCHERS:
        lines = (root / path).read_text().splitlines()
        if "Exec=/usr/bin/opencode-desktop %u" not in lines or "Icon=opencode" not in lines:
            raise ValueError(f"invalid OpenCode launcher: {path}")
    for icon in ICONS:
        if not (root / icon).is_file():
            raise ValueError(f"missing OpenCode icon: {icon}")
    if pkg.debian_revision == "-2":
        for alias in ICON_ALIASES:
            if not (root / alias).is_symlink() or (root / alias).readlink() != Path("opencode.png"):
                raise ValueError(f"invalid OpenCode icon alias: {alias}")


def stage_desktop(pkg: Package, arch: str, manifest: Manifest, deb: Path, stage: Path) -> None:
    target = pkg.targets[arch]
    fields = control_fields(deb)
    expected = {"Package": "opencode", "Version": pkg.version, "Architecture": arch, "Depends": target.depends}
    if any(fields.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{deb.name}: unexpected desktop package identity or dependencies")
    (stage / "DEBIAN").mkdir(parents=True)
    check_scripts(deb, CONTROL_HASHES, stage / "DEBIAN")
    binaries = {target.archive_member, CLI}
    required = {*binaries, *ICONS, *LAUNCHERS, *DOCS, PROFILE, f"{CLI}.version", LINK}
    directories = {str(parent) for name in required for parent in Path(name).parents}
    directories.add("usr/share/opencode/i18n")
    seen = set()
    size = 0
    with (
        subprocess.Popen(["dpkg-deb", "--fsys-tarfile", deb], stdout=subprocess.PIPE) as proc,
        tarfile.open(fileobj=proc.stdout, mode="r|") as archive,
    ):
        for item in archive:
            path = item.name.removeprefix("./")
            size += item.size
            if path in seen or len(seen) >= 2048 or size > 768 * 1024**2 or item.uid or item.gid:
                raise ValueError(f"{deb.name}: invalid payload member {path}")
            seen.add(path)
            if item.isdir() and path in directories and item.mode == 0o755:
                continue
            if path == LINK and item.issym() and item.linkname == "../../usr/bin/opencode":
                (stage / LINK).parent.mkdir(parents=True)
                (stage / LINK).symlink_to("../../usr/bin/opencode-desktop")
                continue
            locale = re.fullmatch(r"usr/share/opencode/i18n/[a-zA-Z0-9_-]+\.(txt|spans)", path)
            if not item.isfile() or (path not in required and not locale) or path == LINK:
                raise ValueError(f"{deb.name}: unexpected payload {path}")
            limit = (384 if path in binaries else 8) * 1024**2
            if not 0 < item.size <= limit or item.mode != (0o755 if path in binaries else 0o644):
                raise ValueError(f"{deb.name}: unexpected size or permissions for {path}")
            output = stage / path
            if path == target.archive_member:
                output = stage / "usr/bin" / target.binary
            elif path in DOCS:
                output = stage / "usr/share/doc" / pkg.name / output.name
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("xb") as stream:
                shutil.copyfileobj(archive.extractfile(item), stream)
            output.chmod(item.mode)
            if path in LAUNCHERS:
                output.write_text(output.read_text().replace("Exec=/usr/bin/opencode %u", "Exec=/usr/bin/opencode-desktop %u"))
    if proc.returncode or required - seen:
        raise ValueError(f"{deb.name}: incomplete desktop payload: {sorted(required - seen)}")
    check_elf(pkg, arch, stage / "usr/bin" / target.binary)
    if pkg.debian_revision == "-2":
        for alias in ICON_ALIASES:
            (stage / alias).symlink_to("opencode.png")
    check_desktop(pkg, arch, stage)
    finalize_package_stage(stage=stage, pkg=pkg, arch=arch, manifest=manifest,
                           license_bodies=license_texts_for(pkg), keep_executables=True)
