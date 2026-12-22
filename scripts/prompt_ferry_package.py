from __future__ import annotations

import hashlib
import shutil
import subprocess
import tarfile
from pathlib import Path

from .common import sha256_file
from .deb import finalize_package_stage
from .manifest import Manifest, Package
from .package_licenses import license_texts_for
from .smoke_package import check_elf, control_fields

SCRIPTS = {
    "postinst": "e75306477c9409a5821d80495f74f5a819de3d4c2e40b6f82e751e17255ec85a",
    "prerm": "bb51f5b105341231dd1c9b221f3848f7461257bc534e97edb0b0ce5e44e5c38f",
    "postrm": "7e106c38d971287edc14266d5b6ab4be2e282bb754f5f6b94a249b2c9179b8dd",
}
UNIT = "usr/lib/systemd/system/prompt-ferry.service"
UNIT_SHA256 = "7f5d94a6e5f8cd3d855ec019e6e909462b1c92e960b84c6b8c260e648ae30c13"


def check_scripts(deb: Path, destination: Path | None = None) -> None:
    expected = {"control", *SCRIPTS}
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
            if item.mode != 0o755 or hashlib.sha256(body).hexdigest() != SCRIPTS[name]:
                raise ValueError(f"{deb.name}: unreviewed {name} script")
            if destination is not None:
                (destination / name).write_bytes(body)
                (destination / name).chmod(0o755)
    if proc.returncode or expected:
        raise ValueError(f"{deb.name}: incomplete control archive")


def stage_prompt_ferry(pkg: Package, arch: str, manifest: Manifest, deb: Path, stage: Path) -> None:
    target = pkg.targets[arch]
    fields = control_fields(deb)
    expected = {"Package": pkg.name, "Architecture": arch, "Version": pkg.version, "Depends": target.depends}
    if any(fields.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{deb.name}: unexpected package identity or dependencies")
    (stage / "DEBIAN").mkdir(parents=True)
    check_scripts(deb, stage / "DEBIAN")
    files = {target.archive_member: (0o755, 128 * 1024 * 1024), UNIT: (0o644, 65536)}
    directories = {str(parent) for path in files for parent in Path(path).parents}
    with (
        subprocess.Popen(["dpkg-deb", "--fsys-tarfile", deb], stdout=subprocess.PIPE) as proc,
        tarfile.open(fileobj=proc.stdout, mode="r|") as archive,
    ):
        for item in archive:
            path = item.name.removeprefix("./")
            if item.isdir() and path in directories and item.mode == 0o755:
                directories.remove(path)
                continue
            if path not in files or not item.isfile() or item.uid or item.gid:
                raise ValueError(f"{deb.name}: unexpected payload {path}")
            mode, limit = files.pop(path)
            if item.mode != mode or not 0 < item.size <= limit:
                raise ValueError(f"{deb.name}: invalid mode or size for {path}")
            output = stage / path
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("xb") as stream:
                shutil.copyfileobj(archive.extractfile(item), stream)
    if proc.returncode or files or sha256_file(stage / UNIT) != UNIT_SHA256:
        raise ValueError(f"{deb.name}: incomplete payload or unreviewed systemd service")
    check_elf(pkg, arch, stage / target.archive_member)
    finalize_package_stage(stage=stage, pkg=pkg, arch=arch, manifest=manifest,
                           license_bodies=license_texts_for(pkg), keep_executables=True)
