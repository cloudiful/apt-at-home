from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

from .catalog import tag_for
from .deb import finalize_package_stage
from .manifest import Manifest, Package
from .package_licenses import license_texts_for
from .smoke_package import check_elf, control_fields

_BINARY = "usr/bin/ghostty"
_LIBRARY = "usr/lib/libgtk4-layer-shell.so"
_PRIVATE = "usr/lib/ghostty/libgtk4-layer-shell.so"
_RUNPATH = "$ORIGIN/../lib/ghostty"
_NOTICE = "usr/share/doc/ghostty/copyright"
_REQUIRED = {
    _BINARY, _LIBRARY, _NOTICE,
    "usr/share/terminfo/x/xterm-ghostty",
    "usr/share/applications/com.mitchellh.ghostty.desktop",
    "usr/share/icons/hicolor/256x256/apps/com.mitchellh.ghostty.png",
    "usr/share/dbus-1/services/com.mitchellh.ghostty.service",
    "usr/lib/systemd/user/app-com.mitchellh.ghostty.service",
    "usr/share/ghostty/shell-integration/bash/ghostty.bash",
    "usr/share/ghostty/shell-integration/zsh/ghostty-integration",
    "usr/share/ghostty/shell-integration/fish/vendor_conf.d/ghostty-shell-integration.fish",
}
_RESOURCES = {
    "usr/share/metainfo/com.mitchellh.ghostty.metainfo.xml",
    "usr/share/bash-completion/completions/ghostty.bash",
    "usr/share/zsh/vendor-completions/_ghostty",
    "usr/share/fish/vendor_completions.d/ghostty.fish",
    "usr/share/man/man1/ghostty.1.gz", "usr/share/man/man5/ghostty.5.gz",
}
_SCRIPTS = {
    "postinst": (
        '#!/bin/sh\nset -e\nif [ "$1" = configure ]; then\n'
        '    update-alternatives --install /usr/bin/x-terminal-emulator x-terminal-emulator /usr/bin/ghostty 40\nfi\n'
    ),
    "prerm": (
        '#!/bin/sh\nset -e\nif [ "$1" = remove ]; then\n'
        '    update-alternatives --remove x-terminal-emulator /usr/bin/ghostty\nfi\n'
    ),
}
SCRIPT_HASHES = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in _SCRIPTS.items()}


def _resource(path: str) -> bool:
    return (
        path in _REQUIRED or path in _RESOURCES
        or path.startswith("usr/share/ghostty/")
        or bool(re.fullmatch(r"usr/share/locale/[\w@.-]+/LC_MESSAGES/com\.mitchellh\.ghostty\.mo", path))
        or bool(re.fullmatch(r"usr/share/icons/hicolor/\d+x\d+(?:@2)?/apps/com\.mitchellh\.ghostty\.png", path))
    )


def check_ghostty(pkg: Package, arch: str, root: Path) -> None:
    for path in (_REQUIRED - {_LIBRARY, _NOTICE}) | {_PRIVATE, "usr/share/doc/ghostty/copyright.community"}:
        if not (root / path).is_file():
            raise ValueError(f"ghostty: missing {path}")
    if not any((root / "usr/share/ghostty/themes").iterdir()):
        raise ValueError("ghostty: missing themes")
    check_elf(pkg, arch, root / _PRIVATE)
    result = subprocess.run(["patchelf", "--print-rpath", root / _BINARY], check=True, capture_output=True, text=True)
    if result.stdout.strip() != _RUNPATH:
        raise ValueError("ghostty: unexpected runtime library path")


def stage_ghostty(pkg: Package, arch: str, manifest: Manifest, deb: Path, stage: Path) -> None:
    fields = control_fields(deb)
    expected = {
        "Package": pkg.name, "Architecture": arch, "Depends": pkg.targets[arch].depends,
        "Version": tag_for(pkg.name, pkg.version).replace("-0-ppa", "-0~ppa"),
    }
    if any(fields.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{deb.name}: unexpected Ghostty package identity or dependencies")
    size = 0
    with (
        subprocess.Popen(["dpkg-deb", "--fsys-tarfile", deb], stdout=subprocess.PIPE) as proc,
        tarfile.open(fileobj=proc.stdout, mode="r|") as archive,
    ):
        for index, item in enumerate(archive):
            path = item.name.removeprefix("./")
            size += item.size
            if index >= 8192 or size > 192 * 1024**2:
                raise ValueError(f"{deb.name}: oversized payload")
            if item.isdir() or not _resource(path):
                continue
            if not item.isfile() or item.uid or item.gid or any(p in ("", ".", "..") for p in path.split("/")):
                raise ValueError(f"{deb.name}: unexpected member {path}")
            if item.mode != (0o755 if path == _BINARY else 0o644):
                raise ValueError(f"{deb.name}: unexpected permissions for {path}")
            output = stage / {_LIBRARY: _PRIVATE, _NOTICE: _NOTICE + ".community"}.get(path, path)
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("xb") as stream:
                shutil.copyfileobj(archive.extractfile(item), stream)
    if proc.returncode:
        raise ValueError(f"{deb.name}: invalid Ghostty archive")
    check_elf(pkg, arch, stage / _BINARY)
    subprocess.run(["patchelf", "--set-rpath", _RUNPATH, stage / _BINARY], check=True)
    check_ghostty(pkg, arch, stage)
    (stage / "DEBIAN").mkdir()
    for name, script in _SCRIPTS.items():
        output = stage / "DEBIAN" / name
        output.write_text(script)
        output.chmod(0o755)
    finalize_package_stage(stage=stage, pkg=pkg, arch=arch, manifest=manifest,
                           license_bodies=license_texts_for(pkg), keep_executables=True)
