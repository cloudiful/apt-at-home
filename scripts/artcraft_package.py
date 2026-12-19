from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

from .deb import finalize_package_stage
from .manifest import Manifest, Package, debian_version
from .package_licenses import license_texts_for
from .smoke_package import ELF_MACHINE, control_fields, elf_header_machine

_CACHE_REFRESH = "dd71f9ebaae3a82d0e7c917630b456fd1f6b4bc55c238d9973d7c86fefd57440"
_SCRIPT_HASHES = {
    "artcraft-launcher": "38aff7c63c94d37e9374390b6a2dbb67da9bcddc666dbd8c635f5b06d1f2a399",
    "figcraft": "851f6e654edc18f6e4bbed77768b32cd999a1e1b32e27e2d3a4e0e3d0d5b5a9b",
}


def _check_control(deb: Path, name: str) -> None:
    allowed = {"control", "md5sums"}
    if name != "art-craft":
        allowed.update(("postinst", "postrm"))
    with (
        subprocess.Popen(["dpkg-deb", "--ctrl-tarfile", deb], stdout=subprocess.PIPE) as proc,
        tarfile.open(fileobj=proc.stdout, mode="r|") as archive,
    ):
        for item in archive:
            if item.isdir() and item.name == ".":
                continue
            key = item.name.removeprefix("./")
            if key not in allowed or not item.isfile() or item.size > 1024 * 1024:
                raise ValueError(f"{deb.name}: unexpected control member {item.name}")
            allowed.remove(key)
            if key in ("postinst", "postrm"):
                digest = hashlib.sha256(archive.extractfile(item).read()).hexdigest()
                if digest != _SCRIPT_HASHES.get(name, _CACHE_REFRESH):
                    raise ValueError(f"{deb.name}: unreviewed {key} script")
    if proc.returncode or allowed:
        raise ValueError(f"{deb.name}: incomplete control archive")


def _reviewed_resource(name: str, path: str) -> bool:
    if name == "art-craft":
        return bool(re.fullmatch(
            r"usr/share/icons/hicolor/(32x32|128x128|256x256@2)/apps/artcraft\.png", path
        ))
    app_id = f"ai.storyteller.{name}"
    return (
        path.startswith((f"usr/share/doc/{name}/", f"usr/share/{name}/"))
        or path in {
            f"usr/share/metainfo/{app_id}.metainfo.xml",
            f"usr/share/mime/packages/{app_id}.xml",
            f"usr/share/thumbnailers/{app_id}.thumbnailer",
            f"usr/share/bash-completion/completions/{name}-cli",
            f"usr/share/fish/vendor_completions.d/{name}-cli.fish",
            f"usr/share/zsh/site-functions/_{name}-cli",
        }
        or (path.startswith(f"usr/share/man/man1/{name}") and path.endswith(".1"))
        or (
            path.startswith("usr/share/icons/hicolor/")
            and path.removesuffix(".attribution").endswith((f"/apps/{app_id}.png", f"/apps/{app_id}.svg"))
        )
    )


def check_artcraft_deb(
    pkg: Package, arch: str, manifest: Manifest, deb: Path, *, studio_stage: Path | None = None,
) -> None:
    fields = control_fields(deb)
    version = pkg.version if pkg.name == "art-craft" else debian_version(pkg, manifest)
    expected = {
        "Package": pkg.name, "Architecture": arch, "Version": version,
        "Depends": pkg.targets[arch].depends,
    }
    for key, value in expected.items():
        if fields.get(key) != value:
            raise ValueError(f"{deb.name}: unexpected {key}: {fields.get(key)!r}")
    unknown = fields.keys() - expected.keys() - {
        "Section", "Priority", "Maintainer", "Installed-Size", "Homepage",
        "Description", "Recommends", "Suggests",
    }
    if unknown:
        raise ValueError(f"{deb.name}: unreviewed control fields {sorted(unknown)}")
    _check_control(deb, pkg.name)
    target = pkg.targets[arch]
    binaries = {target.archive_member, *target.additional_binaries}
    licenses = license_texts_for(pkg)
    notices = {
        f"usr/share/doc/{pkg.name}/{name}": text.encode()
        for name, text in zip(("LICENSE-MIT", "LICENSE-APACHE"), licenses, strict=True)
    }
    desktop = f"usr/share/applications/ai.storyteller.{pkg.name}.desktop"
    if studio_stage is not None:
        desktop = "usr/share/applications/ArtCraft.desktop"
        notices.clear()
    required = {desktop, *binaries, *notices}
    seen = set()
    files = set()
    completion = f"usr/share/zsh/site-functions/_{pkg.name}-cli"
    size = 0
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", deb], stdout=subprocess.PIPE) as proc:
        assert proc.stdout is not None
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            for item in archive:
                path = item.name.removeprefix("./")
                size += item.size
                if (
                    path in seen or any(part in ("", ".", "..") for part in path.split("/"))
                    or item.uid or item.gid or len(seen) >= 4096 or size > 1024**3
                ):
                    raise ValueError(f"{deb.name}: invalid payload member {path}")
                seen.add(path)
                if item.isdir() and item.mode == 0o755 and (path == "usr" or path.startswith("usr/")):
                    continue
                if (
                    item.issym() and path == f"usr/share/zsh/vendor-completions/_{pkg.name}-cli"
                    and item.linkname == f"/{completion}" and studio_stage is None
                ):
                    required.add(completion)
                    continue
                if not item.isfile() or item.mode != (0o755 if path in binaries else 0o644):
                    raise ValueError(f"{deb.name}: unexpected type or mode for {path}")
                files.add(path)
                if path in binaries:
                    stream = archive.extractfile(item)
                    header = stream.read(20)
                    if elf_header_machine(header, Path(path)) != ELF_MACHINE[arch]:
                        raise ValueError(f"{deb.name}: wrong ELF architecture for {path}")
                    if studio_stage is not None:
                        binary = studio_stage / path
                        binary.parent.mkdir(parents=True, exist_ok=True)
                        with binary.open("xb") as output:
                            output.write(header)
                            shutil.copyfileobj(stream, output)
                    continue
                elif path in notices:
                    if item.size != len(notices[path]) or archive.extractfile(item).read() != notices[path]:
                        raise ValueError(f"{deb.name}: license mismatch for {path}")
                elif path != desktop and not _reviewed_resource(pkg.name, path):
                    raise ValueError(f"{deb.name}: unreviewed payload path {path}")
                if studio_stage is not None:
                    archive.extract(item, studio_stage, filter="data")
    if proc.returncode or required - files:
        raise ValueError(f"{deb.name}: incomplete payload, missing {sorted(required - files)}")
    if studio_stage is not None:
        finalize_package_stage(
            stage=studio_stage, pkg=pkg, arch=arch, manifest=manifest, license_bodies=licenses,
        )
