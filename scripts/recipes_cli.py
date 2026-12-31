"""Reviewed CLI and Kandev standard-server release recipes."""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .recipes import Recipe

_GNU = MappingProxyType({
    "amd64": "x86_64-unknown-linux-gnu",
    "arm64": "aarch64-unknown-linux-gnu",
})
_GNU_LIBC = MappingProxyType({
    "amd64": "libc6 (>= 2.34), libgcc-s1",
    "arm64": "libc6 (>= 2.34), libgcc-s1",
})
_UV_LIBC = MappingProxyType({
    "amd64": "libc6 (>= 2.17), libgcc-s1",
    "arm64": "libc6 (>= 2.28), libgcc-s1",
})
_MUSL = MappingProxyType({
    "amd64": "x86_64-unknown-linux-musl",
    "arm64": "aarch64-unknown-linux-musl",
})
# fzf does not embed a released version or a Rust triple in its asset name.
_NO_TRIPLES = MappingProxyType({})
_TREE_SITTER = MappingProxyType({"amd64": "x64", "arm64": "arm64"})
_TREE_SITTER_LIBC = MappingProxyType({
    "amd64": "libc6 (>= 2.39), libgcc-s1",
    "arm64": "libc6 (>= 2.39), libgcc-s1",
})
# chezmoi's default arm64 archive is static; only the amd64 build is glibc-linked.
_CHEZMOI_LIBC = MappingProxyType({"amd64": "libc6 (>= 2.34)"})
# Bun publishes one ZIP per architecture, with its own short triple names.
_BUN = MappingProxyType({
    "amd64": "x64",
    "arm64": "aarch64",
})
# Bun's Linux binaries link against glibc 2.17 and libgcc.
_BUN_LIBC = MappingProxyType({
    "amd64": "libc6 (>= 2.17), libgcc-s1",
    "arm64": "libc6 (>= 2.17), libgcc-s1",
})
# The Forgejo CLI publishes one GNU tarball per architecture, named with its
# own short architecture names.
_FORGEJO_LIBC = MappingProxyType({"amd64": "x86_64", "arm64": "aarch64"})
# Both Forgejo CLI builds link against OpenSSL, zlib, and glibc 2.39.
_FORGEJO_LIBC_DEPENDS = MappingProxyType({
    "amd64": "libc6 (>= 2.39), libgcc-s1, libssl3t64, zlib1g",
    "arm64": "libc6 (>= 2.39), libgcc-s1, libssl3t64, zlib1g",
})
# OpenCode publishes its official CLI through npm: one wrapper package that
# names the platform packages, one platform package per Linux architecture,
# each named with its own short target triple.
_OPENCODE = MappingProxyType({"amd64": "x64", "arm64": "arm64"})
# Both OpenCode builds link against glibc 2.17 and need nothing beyond it.
_OPENCODE_LIBC = MappingProxyType({
    "amd64": "libc6 (>= 2.17)",
    "arm64": "libc6 (>= 2.17)",
})
# Pi publishes one standalone bundle per architecture, named with its own
# short architecture names.
_PI = MappingProxyType({"amd64": "x64", "arm64": "arm64"})
# Both Pi builds link against glibc 2.17 and need nothing beyond it.
_PI_LIBC = MappingProxyType({
    "amd64": "libc6 (>= 2.17)",
    "arm64": "libc6 (>= 2.17)",
})
# Woodpecker publishes an official Debian package for amd64 and a tarball for
# arm64. The official layout installs under /usr/local and carries its own
# reviewed systemd unit and system-user preinstall script.
_WOODPECKER_DEB = MappingProxyType({
    "amd64": "{upstream}_{version}_{arch}.deb",
})
# The signed -1 baseline installed flat /usr/bin commands from these archives.
_WOODPECKER_LEGACY = MappingProxyType({
    "amd64": "{upstream}_linux_{arch}.tar.gz",
    "arm64": "{upstream}_linux_{arch}.tar.gz",
})


_DESKTOP_ASSET = "{upstream}-linux-{arch}.deb"
_GHOSTTY_ASSET = "ghostty_{version}_{arch}_trixie.deb"
_GHOSTTY_DEPENDS = (
    "libadwaita-1-0 (>= 1.5~beta), libc6 (>= 2.38), libegl1, libfontconfig1 (>= 2.12.6), "
    "libfreetype6 (>= 2.9.1), libglib2.0-0t64 (>= 2.76.0), libgtk-4-1 (>= 4.15.4), "
    "libharfbuzz0b (>= 0.9.42), libonig5 (>= 6.9.5), libwayland-client0 (>= 1.20.0), "
    "libx11-6, init-system-helpers (>= 1.52)"
)
_DESKTOP_DEPENDS = (
    "libc6, libgcc-s1, libstdc++6, libasound2t64 | libasound2, libfontconfig1, "
    "libxkbcommon0, libwayland-client0, libx11-6, libnss3, libnspr4, libatk1.0-0t64 | "
    "libatk1.0-0, libatk-bridge2.0-0t64 | libatk-bridge2.0-0, libcups2t64 | libcups2, "
    "libdrm2, libdbus-1-3, libxcomposite1, libxdamage1, libxfixes3, libxrandr2, "
    "libgbm1, libpango-1.0-0, libcairo2"
)


DOTNET_CHANNELS = ("10.0",)
_DOTNET_ARCHES = MappingProxyType({"amd64": "x64", "arm64": "arm64"})
_DOTNET_DEPENDS = (
    "ca-certificates, libc6 (>= 2.34), libgcc-s1, libgssapi-krb5-2, "
    "libicu76 | libicu72, libssl3t64 | libssl3, libstdc++6, zlib1g"
)


def make_cli_recipes(recipe_type: type[Recipe]) -> dict[str, Recipe]:
    dotnet = {}
    for channel in ("", *DOTNET_CHANNELS):
        name = f"dotnet-sdk-{channel}" if channel else "dotnet"
        dotnet[name] = recipe_type(
            name=name, upstream="dotnet-sdk", repo="dotnet/sdk", tag_prefix="v",
            source="dotnet", license_source="github", license_id="MIT", license_path="LICENSE.TXT",
            asset="dotnet-sdk-{version}-linux-{triple}.tar.gz", member="dotnet",
            binary=f"dotnet-{channel}" if channel else "dotnet", triples=_DOTNET_ARCHES,
            depends=MappingProxyType(dict.fromkeys(_DOTNET_ARCHES, _DOTNET_DEPENDS if channel else "")),
            conflicts="" if channel else "dotnet-host", bundle_type="dotnet",
            debian_revision="" if channel else "-2",
            max_archive_bytes=320 * 1024 * 1024,
        )
    return {
        **dotnet,
        "bottom": recipe_type(
            name="bottom",
            upstream="bottom",
            repo="ClementTsang/bottom",
            tag_prefix="",
            license_id="MIT",
            license_path="LICENSE",
            asset="{upstream}_{triple}.tar.gz",
            member="{binary}",
            binary="btm",
            triples=_GNU,
            depends=_GNU_LIBC,
        ),
        "uv": recipe_type(
            name="uv",
            upstream="uv",
            repo="astral-sh/uv",
            tag_prefix="",
            license_id="MIT OR Apache-2.0",
            license_path="LICENSE-MIT",
            asset="{upstream}-{triple}.tar.gz",
            member="{prefix}/{binary}",
            binary="uv",
            triples=_GNU,
            depends=_UV_LIBC,
            additional_members=MappingProxyType({"{prefix}/uvx": "uvx"}),
            extra_license_paths=("LICENSE-APACHE",),
        ),
        "zoxide": recipe_type(
            name="zoxide",
            upstream="zoxide",
            repo="ajeetdsouza/zoxide",
            tag_prefix="v",
            license_id="MIT",
            license_path="LICENSE",
            asset="{upstream}-{version}-{triple}.tar.gz",
            member="{binary}",
            binary="zoxide",
            triples=_MUSL,
        ),
        "kandev": recipe_type(
            name="kandev",
            upstream="kandev",
            repo="kdlbs/kandev",
            tag_prefix="v",
            license_id="AGPL-3.0-or-later",
            license_path="LICENSE",
            asset="{upstream}-linux-{triple}.tar.gz",
            member="kandev/bin/kandev",
            binary="kandev",
            triples=MappingProxyType({"amd64": "x64", "arm64": "arm64"}),
            depends=MappingProxyType({
                "amd64": "libc6 (>= 2.34)",
                "arm64": "libc6 (>= 2.34)",
            }),
            bundle_type="kandev-standard",
        ),
        "pi": recipe_type(
            name="pi",
            upstream="pi",
            repo="earendil-works/pi",
            tag_prefix="v",
            license_id="MIT",
            license_path="LICENSE",
            asset="pi-linux-{triple}.tar.gz",
            member="{upstream}/{binary}",
            binary="pi",
            triples=_PI,
            depends=_PI_LIBC,
            bundle_type="pi-standard",
        ),
        "bun": recipe_type(
            name="bun",
            upstream="bun",
            repo="oven-sh/bun",
            tag_prefix="bun-v",
            # Upstream's notice is a combined one: Bun itself is MIT, and the
            # published binary statically links LGPL-2.1 and other components.
            license_id="MIT AND LGPL-2.1-or-later",
            license_path="LICENSE.md",
            asset="{upstream}-linux-{triple}.zip",
            member="{prefix}/{binary}",
            binary="bun",
            triples=_BUN,
            depends=_BUN_LIBC,
            debian_revision="-2",
            max_archive_bytes=128 * 1024 * 1024,
            max_binary_bytes=256 * 1024 * 1024,
        ),
        "bw-cli": recipe_type(
            name="bw-cli",
            upstream="bw",
            repo="bitwarden/clients",
            tag_prefix="cli-v",
            exact_tag_release=True,
            license_id="GPL-3.0-only",
            license_path="LICENSE.txt",
            extra_license_paths=("LICENSE_GPL.txt",),
            asset="{upstream}-oss-{triple}-{version}.zip",
            member="{binary}",
            binary="bw",
            triples=MappingProxyType({"amd64": "linux", "arm64": "linux-arm64"}),
            depends=MappingProxyType({
                "amd64": "libc6 (>= 2.28), libgcc-s1, libstdc++6 (>= 5.2)",
                "arm64": "libc6 (>= 2.29), libgcc-s1, libstdc++6 (>= 9)",
            }),
            max_binary_bytes=192 * 1024 * 1024,
        ),
        "forgejo-cli": recipe_type(
            name="forgejo-cli",
            upstream="forgejo-cli",
            # The personal-use fork of the Forgejo CLI publishes its own
            # releases on GitHub, beside the upstream tags it carries.
            repo="cloudiful/forgejo-cli",
            tag_prefix="v",
            license_id="MIT OR Apache-2.0",
            license_path="LICENSE-MIT",
            asset="{upstream}-{triple}-linux.tar.gz",
            member="{binary}",
            binary="fj",
            triples=_FORGEJO_LIBC,
            depends=_FORGEJO_LIBC_DEPENDS,
            # The fork's own release tag carries its revision suffix, so the
            # highest reviewed fork tag is selected from the tag list.
            exact_tag_release=True,
            # The CLI reports its version through a subcommand, not a flag.
            smoke=("version",),
            extra_license_paths=("LICENSE-APACHE",),
        ),
        "fd-find": recipe_type(
            name="fd-find",
            upstream="fd",
            repo="sharkdp/fd",
            tag_prefix="v",
            license_id="MIT OR Apache-2.0",
            license_path="LICENSE-MIT",
            asset="{upstream}-v{version}-{triple}.tar.gz",
            # Upstream's archive member is `fd`; Debian installs it as fdfind
            # so it cannot collide with the fdclone package's /usr/bin/fd.
            member="{prefix}/fd",
            binary="fdfind",
            triples=_MUSL,
            extra_license_paths=("LICENSE-APACHE",),
        ),
        "fzf": recipe_type(
            name="fzf",
            upstream="fzf",
            repo="junegunn/fzf",
            tag_prefix="v",
            license_id="MIT",
            license_path="LICENSE",
            asset="{upstream}-{version}-linux_{arch}.tar.gz",
            member="{binary}",
            binary="fzf",
            triples=_NO_TRIPLES,
        ),
        "tree-sitter-cli": recipe_type(
            name="tree-sitter-cli",
            upstream="tree-sitter",
            repo="tree-sitter/tree-sitter",
            tag_prefix="v",
            license_id="MIT",
            license_path="LICENSE",
            asset="{upstream}-cli-linux-{triple}.zip",
            member="{binary}",
            binary="tree-sitter",
            triples=_TREE_SITTER,
            depends=_TREE_SITTER_LIBC,
        ),
        "chezmoi": recipe_type(
            name="chezmoi",
            upstream="chezmoi",
            repo="twpayne/chezmoi",
            tag_prefix="v",
            license_id="MIT",
            license_path="LICENSE",
            asset="{upstream}_{version}_linux_{arch}.tar.gz",
            member="{binary}",
            binary="chezmoi",
            triples=_NO_TRIPLES,
            depends=_CHEZMOI_LIBC,
        ),
        "opencode": recipe_type(
            name="opencode",
            upstream="opencode",
            repo="anomalyco/opencode",
            tag_prefix="v",
            license_id="MIT",
            license_path="LICENSE",
            # OpenCode V2 is distributed only through the official npm
            # registry: the wrapper names the platform packages, and each
            # reviewed architecture uses the ordinary (non-baseline) build.
            source="npm",
            npm_package="@opencode/cli",
            npm_packages=MappingProxyType({
                "amd64": "@opencode/cli-linux-x64",
                "arm64": "@opencode/cli-linux-arm64",
            }),
            # The release comes from the registry, while the tagged license
            # text lives in the project's own repository.
            license_source="github",
            asset="cli-linux-{triple}-{version}.tgz",
            member="package/bin/opencode",
            binary="opencode",
            triples=_OPENCODE,
            depends=_OPENCODE_LIBC,
            # The official archive is about 114MiB and its binary about
            # 240MiB, above the legacy ceilings, so this reviewed package
            # carries its own reviewed ones.
            max_archive_bytes=160 * 1024 * 1024,
            max_binary_bytes=384 * 1024 * 1024,
        ),
        "opencode-desktop": recipe_type(
            name="opencode-desktop", upstream="opencode-desktop", repo="anomalyco/opencode",
            debian_revision="-2",
            tag_prefix="v", license_id="MIT", license_path="LICENSE",
            asset=_DESKTOP_ASSET, assets=MappingProxyType(dict.fromkeys(_OPENCODE, _DESKTOP_ASSET)),
            official_deb_arches=tuple(_OPENCODE), member="usr/bin/opencode", binary="opencode-desktop",
            depends=MappingProxyType(dict.fromkeys(_OPENCODE, _DESKTOP_DEPENDS)),
            max_archive_bytes=224 * 1024 * 1024,
        ),
        "prompt-ferry": recipe_type(
            name="prompt-ferry",
            upstream="prompt-ferry",
            repo="cloudiful/prompt-ferry",
            tag_prefix="v",
            license_id="Apache-2.0",
            license_path="LICENSE",
            asset="{upstream}_{version}_{arch}.deb",
            assets=MappingProxyType({"amd64": "{upstream}_{version}_{arch}.deb"}),
            arches=("amd64",),
            official_deb_arches=("amd64",),
            member="usr/bin/{binary}",
            binary="prompt-ferry",
            triples=_NO_TRIPLES,
            depends=MappingProxyType({
                "amd64": "adduser, libc6 (>= 2.39), libgcc-s1, ca-certificates, init-system-helpers",
            }),
        ),
        "ghostty": recipe_type(
            name="ghostty", upstream="ghostty", repo="mkasberg/ghostty-ubuntu",
            tag_prefix="", license_id="MIT", license_path="LICENSE",
            asset=_GHOSTTY_ASSET, assets=MappingProxyType(dict.fromkeys(("amd64", "arm64"), _GHOSTTY_ASSET)),
            official_deb_arches=("amd64", "arm64"), member="usr/bin/ghostty", binary="ghostty",
            depends=MappingProxyType(dict.fromkeys(("amd64", "arm64"), _GHOSTTY_DEPENDS)),
            max_archive_bytes=64 * 1024**2, smoke=("+version",),
        ),
        "glab": recipe_type(
            name="glab",
            upstream="glab",
            repo="gitlab-org/cli",
            tag_prefix="v",
            license_id="MIT",
            license_path="LICENSE",
            # GitLab publishes the release archives, checksums, and the tagged
            # license on its own host. Both Linux builds are static Go ELFs.
            source="gitlab",
            asset="{upstream}_{version}_linux_{arch}.tar.gz",
            member="bin/{binary}",
            binary="glab",
            triples=_NO_TRIPLES,
            # The CLI reports its version through a subcommand, not a flag.
            smoke=("version",),
        ),
        "woodpecker-agent": recipe_type(
            name="woodpecker-agent",
            upstream="woodpecker-agent",
            repo="woodpecker-ci/woodpecker",
            tag_prefix="v",
            license_id="Apache-2.0",
            license_path="LICENSE",
            asset="{upstream}_linux_{arch}.tar.gz",
            assets=_WOODPECKER_DEB,
            official_deb_arches=("amd64",),
            debian_revision="-2",
            member="{binary}",
            binary="woodpecker-agent",
            binary_dir="usr/local/bin",
            legacy_assets=_WOODPECKER_LEGACY,
            legacy_through="3.20.1",
            triples=_NO_TRIPLES,
        ),
        "woodpecker-cli": recipe_type(
            name="woodpecker-cli",
            upstream="woodpecker-cli",
            repo="woodpecker-ci/woodpecker",
            tag_prefix="v",
            license_id="Apache-2.0",
            license_path="LICENSE",
            asset="{upstream}_linux_{arch}.tar.gz",
            assets=_WOODPECKER_DEB,
            official_deb_arches=("amd64",),
            debian_revision="-2",
            member="{binary}",
            binary="woodpecker-cli",
            binary_dir="usr/local/bin",
            legacy_assets=_WOODPECKER_LEGACY,
            legacy_through="3.20.1",
            triples=_NO_TRIPLES,
        ),
    }
