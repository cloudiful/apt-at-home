"""Decide what an update run should build from the trusted baseline and discovery.

The published baseline is authoritative for what exists: it is never edited by a
newer working catalog, and a catalog package that the baseline does not carry is
merged in as an addition rather than a replacement. Every candidate version must
strictly advance the entry it applies to, every overlay is re-validated through
the manifest parser, and an unchanged plan stays empty so a second run has
nothing left to do. A publication instant known by more than one same-version
input must agree across all of them, so precedence never hides a conflict. The
default is strict; an explicit keep-blocked plan may instead retain an
already-published package at its exact baseline entry after a bounded candidate
failure and report it as deferred.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .catalog import (
    KNOWN_PACKAGES,
    additional_binaries_for,
    arches_for,
    archive_member,
    binary_name,
    canonical_source_for,
    conflicts_for,
    debian_revision_for,
    depends_for,
    dotnet_channel,
    expected_license_for,
    install_tree_for,
    official_deb_for,
    replaces_for,
)
from .manifest import (
    Manifest,
    check_published_at,
    effective_debian_revision,
    parse_baseline_manifest,
    parse_manifest,
    parse_package,
)
from .recipes import RETIRED_RECIPES
from .upstream import Candidate
from .upstream_assets import version_key


@dataclass(frozen=True)
class Deferred:
    """One package retained at its trusted baseline version.

    A deferred package was blocked by a bounded per-package candidate failure
    while `keep_blocked` was explicit; its manifest entry is the original
    baseline entry, not an overlay. `stage` names where planning refused it.
    """

    name: str
    stage: str
    detail: str
    retained_version: str


DEFERRED_STAGES = ("candidate", "discovery", "downgrade", "immutable")


class _CandidateBlocked(ValueError):
    """A bounded per-package planning failure that `keep_blocked` may retain."""

    def __init__(self, stage: str, detail: str) -> None:
        super().__init__(detail)
        self.stage = stage


_PACKAGE_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]{0,62}\Z")


def selected_package_names(selected: str | Iterable[str]) -> tuple[str, ...]:
    names = (selected,) if isinstance(selected, str) else tuple(selected)
    if not names:
        raise ValueError("a selected package name is required")
    if len(set(names)) != len(names):
        raise ValueError("a selected package name is repeated")
    for name in names:
        if not isinstance(name, str) or not _PACKAGE_NAME.fullmatch(name):
            raise ValueError(f"malformed package name: {name!r}")
        if name not in KNOWN_PACKAGES:
            raise ValueError(f"unknown package: {name!r}")
    expanded = set(names)
    if "dotnet" in expanded or any(
        name.startswith("dotnet-sdk-") for name in expanded
    ):
        expanded.add("dotnet")
        expanded.update(
            name for name in KNOWN_PACKAGES if name.startswith("dotnet-sdk-")
        )
    return tuple(sorted(expanded))


def _validated_rebuilt(name: str, entry: dict[str, object], *, catalog: Manifest) -> None:
    """Re-validate a candidate-derived package entry before accepting it."""
    try:
        if name == "dotnet":
            parse_package(entry)
            return
        parse_manifest(
            {
                "maintainer": catalog.maintainer,
                "section": catalog.section,
                "priority": catalog.priority,
                "debian_revision": catalog.debian_revision,
                "packages": [entry],
            }
        )
    except ValueError as exc:
        raise ValueError(f"{name} reconstructed entry is invalid: {exc}") from exc


@dataclass(frozen=True)
class UpdatePlan:
    """What one update run would do; nothing to change means a no-op.

    `changed` names the packages whose targets this run rebuilds, and
    `metadata_changed` names the packages whose publication instant this run
    fills in. A run that changes neither is a no-op. `deferred` records the
    packages an explicit `keep_blocked` run retained at their baseline version
    after a bounded candidate failure; every other package still plans normally.
    """

    baseline_release_id: str | None
    baseline_manifest: Manifest
    manifest_data: dict[str, object]
    manifest: Manifest
    changed: tuple[str, ...]
    versions: dict[str, str]
    metadata_changed: tuple[str, ...] = ()
    deferred: tuple[Deferred, ...] = ()

    @property
    def is_noop(self) -> bool:
        return not self.changed and not self.metadata_changed and not self.removed

    @property
    def removed(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                {pkg.name for pkg in self.baseline_manifest.packages}
                - {pkg.name for pkg in self.manifest.packages}
            )
        )

    @property
    def is_bootstrap(self) -> bool:
        """Fresh storage has no pool to keep, so every package is built."""
        return self.baseline_release_id is None

    @property
    def added(self) -> tuple[str, ...]:
        """Catalog packages this run introduces to a published release."""
        return tuple(
            sorted(
                {pkg.name for pkg in self.manifest.packages}
                - {pkg.name for pkg in self.baseline_manifest.packages}
            )
        )


def _published_at(entry: dict[str, object]) -> str:
    """The publication instant a manifest entry declares, or the empty unknown."""
    value = entry.get("upstream_published_at", "")
    return value if isinstance(value, str) else ""


def merge_catalog(baseline_data: dict[str, object], catalog_data: dict[str, object]) -> list[dict[str, object]]:
    """Return baseline package entries plus catalog packages the baseline lacks.

    Order and content follow the baseline for everything it already carries, so
    a catalog that pins an older version can never overwrite a published newer
    one; only genuinely new names are appended, in catalog order.

    A baseline entry that carries no publication instant borrows the catalog's
    one, but only for the very same version: a date belongs to one release, so
    a catalog entry for another version never dates a published release. An
    instant both sides know must already agree: `build_plan` refuses a
    disagreement before this merge runs, so the copy that keeps baseline
    precedence can never silently drop a conflicting pinned value.
    """
    baseline_entries = baseline_data.get("packages")
    catalog_entries = catalog_data.get("packages")
    if not isinstance(baseline_entries, list) or not isinstance(catalog_entries, list):
        raise ValueError("manifest packages must be a list")
    present = {
        entry.get("name") for entry in baseline_entries if isinstance(entry, dict)
    }
    merged = copy.deepcopy(baseline_entries)
    catalog_by_name = {
        entry.get("name"): entry
        for entry in catalog_entries
        if isinstance(entry, dict)
    }
    for entry in merged:
        if not isinstance(entry, dict) or _published_at(entry):
            continue
        other = catalog_by_name.get(entry.get("name"))
        if not isinstance(other, dict):
            continue
        if str(other.get("version")) != str(entry.get("version")):
            continue
        published_at = _published_at(other)
        if published_at:
            entry["upstream_published_at"] = published_at
    merged.extend(
        copy.deepcopy(entry)
        for entry in catalog_entries
        if isinstance(entry, dict) and entry.get("name") not in present
    )
    return [
        entry for entry in merged
        if not isinstance(entry, dict) or entry.get("name") not in RETIRED_RECIPES
    ]


def _payload_source(name: str, version: str, arch: str) -> dict[str, object]:
    """Return the reviewed payload source and any additional command members."""
    tree = install_tree_for(name, version, arch)
    if tree:
        return {"install_tree": tree}
    source: dict[str, object] = {"archive_member": archive_member(name, version, arch)}
    additional = additional_binaries_for(name, version, arch)
    if additional:
        source["additional_binaries"] = additional
    return source


def _target_for(
    name: str, version: str, arch: str, override: dict[str, str]
) -> dict[str, object]:
    """Return one architecture's reviewed target from its discovered asset."""
    target: dict[str, object] = {
        "url": override["url"],
        "sha256": override["sha256"],
        **_payload_source(name, version, arch),
        "binary": binary_name(name),
        "depends": depends_for(name, arch, version),
    }
    if official_deb_for(name, arch):
        target["official_deb"] = True
    return target


def overlay_package(
    entry: dict[str, object], candidate: Candidate, *, preserve_targets: bool = False
) -> dict[str, object]:
    """Return one package entry at the candidate's version.

    The URL, digest, tag-bound license URL, archive member, installed binary, and
    declared dependencies are all recomputed from the reviewed recipe, so a
    nested member moves with the version and an architecture that gains a
    runtime dependency gains it here too. Only the reviewed architectures are
    emitted. With `preserve_targets`, a target the entry already declares is
    copied unchanged and only a missing reviewed architecture is added, which is
    how a same-version architecture expansion keeps published bytes. The result
    must re-validate through `parse_manifest`.

    The publication instant follows the version: a new version takes the
    candidate's date and drops the old one when the candidate knows none,
    because a date belongs to exactly one release. A preserved version keeps
    the date the entry already carries. A version advance also takes the
    candidate's unambiguous upstream attribution; every other case, and a
    candidate without one, keeps the entry's reviewed curated string.
    """
    name = str(entry.get("name"))
    license_id = entry.get("license")
    expected = expected_license_for(name)
    if license_id != expected:
        raise ValueError(
            f"{name} license {license_id!r} is not the expected {expected!r}"
        )
    targets = entry.get("targets")
    if not isinstance(targets, dict):
        raise ValueError(f"{name} manifest entry has no targets object")
    version = candidate.version
    relations = {"conflicts": conflicts_for(name), "replaces": replaces_for(name)}
    updated_targets: dict[str, object] = {}
    for arch in arches_for(name, version):
        published = targets.get(arch)
        if preserve_targets and isinstance(published, dict):
            updated_targets[arch] = copy.deepcopy(published)
            continue
        override = candidate.targets.get(arch)
        if override is None:
            raise ValueError(f"{name} has no discovered target for {arch}")
        updated_targets[arch] = _target_for(name, version, arch, override)
    extras = {"extra_license_urls": list(candidate.extra_license_urls)}
    published_at = (
        _published_at(entry) if preserve_targets else candidate.upstream_published_at
    )
    advancing = version_key(candidate.version) > version_key(
        str(entry.get("version"))
    )
    revision = debian_revision_for(name)
    result = {
        **{key: value for key, value in entry.items() if key not in relations},
        **{key: value for key, value in relations.items() if value},
        **(extras if candidate.extra_license_urls else {}),
        "version": version,
        "license_url": candidate.license_url,
        "targets": updated_targets,
    }
    if revision:
        result["debian_revision"] = revision
    else:
        result.pop("debian_revision", None)
    if advancing and candidate.attribution:
        result["copyright"] = candidate.attribution
    if published_at:
        result["upstream_published_at"] = published_at
    else:
        result.pop("upstream_published_at", None)
    return result


def origin_changed(name: str, published_version: str, candidate: Candidate) -> bool:
    """Whether the package's upstream origin differs from the published one.

    A package whose upstream moved is published from another repository, so
    the release it replaces describes another product. Both origins are the
    reviewed ones, so a version bump inside one origin never changes them.
    """
    return canonical_source_for(name, published_version) != canonical_source_for(
        name, candidate.version
    )


def refresh_origin_metadata(
    entry: dict[str, object], *, name: str, catalog: Manifest
) -> None:
    """Take the package's homepage and description from the reviewed catalog.

    A package whose upstream origin changed is described by the reviewed
    catalog, not by the release it replaces: the published entry still names
    the old upstream's homepage and description. A catalog that carries no
    metadata for it fails closed, so the metadata of the replaced release is
    never published as the new one's.
    """
    pkg = next((p for p in catalog.packages if p.name == name), None)
    if pkg is None or not pkg.homepage.strip() or not pkg.description.strip():
        raise ValueError(
            f"{name} changed its upstream origin and the reviewed catalog "
            "carries no homepage and description for it; refusing to publish "
            "the metadata of the release it replaces"
        )
    entry["homepage"] = pkg.homepage
    entry["description"] = pkg.description


def check_same_version_immutable(entry: dict[str, object], candidate: Candidate) -> None:
    """Refuse to treat an unchanged version as a no-op when its bytes changed.

    A published release is immutable, so a stable version whose upstream asset
    digest moved is not "already up to date": it is a republished tag, and
    rebuilding it would overwrite an existing .deb under a version clients have
    already installed. The run stops and names the architecture instead.

    Every field a published target declares must still be exactly what the
    reviewed recipe derives for that target. A published baseline that predates
    one reviewed architecture asset may omit that target only; adding it later
    is an expansion, never a reason to rewrite an existing one. A published
    publication instant is immutable for the same reason: a release that was
    published at one instant cannot be republished at another.
    """
    if entry.get("license_url") != candidate.license_url:
        raise ValueError(
            f"{candidate.name} {candidate.version} license source changed; "
            "a published release is immutable"
        )
    extra_urls = entry.get("extra_license_urls", [])
    if not isinstance(extra_urls, list) or tuple(extra_urls) != candidate.extra_license_urls:
        raise ValueError(
            f"{candidate.name} {candidate.version} supplemental license sources changed; "
            "a published release is immutable"
        )
    published_at = _published_at(entry)
    candidate_at = candidate.upstream_published_at
    if published_at and candidate_at and published_at != candidate_at:
        raise ValueError(
            f"{candidate.name} {candidate.version} upstream release date changed; "
            "a published release is immutable"
        )
    targets = entry.get("targets")
    if not isinstance(targets, dict):
        raise ValueError(f"{candidate.name} manifest entry has no targets object")
    reviewed = arches_for(candidate.name, candidate.version)
    for arch in targets:
        if arch not in reviewed:
            raise ValueError(
                f"{candidate.name} baseline declares {arch}, which the reviewed "
                "recipe no longer publishes"
            )
    for arch in reviewed:
        published = targets.get(arch)
        if not isinstance(published, dict):
            if candidate.targets.get(arch) is None:
                raise ValueError(
                    f"{candidate.name} {candidate.version} {arch} has no discovered "
                    "upstream release asset"
                )
            continue
        override = candidate.targets.get(arch)
        if override is None:
            raise ValueError(
                f"{candidate.name} {candidate.version} {arch} has no discovered "
                "upstream release asset"
            )
        expected = _target_for(candidate.name, candidate.version, arch, override)
        for field, value in published.items():
            if expected.get(field) != value:
                raise ValueError(
                    f"{candidate.name} {candidate.version} {arch} {field} changed "
                    "in the published recipe; a published release is immutable and "
                    "a changed baseline target must not be silently replaced"
                )


def check_known_same_version_dates(
    name: str, version: str, *known: tuple[str, str]
) -> None:
    """Refuse two different known publication instants for one release.

    The committed catalog, the signed baseline, and the discovered candidate all
    describe the same upstream release, so any of them that knows an instant for
    this version must agree with the others. The check runs before the merge can
    drop one of them: merging keeps the baseline's value for precedence, and
    that precedence must never hide a disagreement about when the release was
    published. Each entry is `(source, value)` so a refusal names which inputs
    disagreed.
    """
    seen: dict[str, list[str]] = {}
    for source, value in known:
        if value:
            seen.setdefault(value, []).append(source)
    if len(seen) > 1:
        detail = ", ".join(
            f"{'/'.join(sources)} {value}" for value, sources in sorted(seen.items())
        )
        raise ValueError(
            f"{name} {version} has conflicting upstream release dates: {detail}; "
            "a published release is immutable"
        )


def known_dates_by_version(
    baseline: Manifest,
    catalog: Manifest,
    candidates: dict[str, Candidate],
    *,
    names: set[str],
) -> dict[tuple[str, str], list[tuple[str, str]]]:
    """Every known publication instant, grouped by its own package version.

    A date belongs to exactly one release, so only instants that share a
    `(package, version)` may be compared: a baseline left behind at an older
    version never constrains the date of the version the catalog and the
    candidate now describe. Grouping here, before the merge rewrites an entry,
    keeps every input pair independently comparable.
    """
    groups: dict[tuple[str, str], list[tuple[str, str]]] = {}

    def record(source: str, name: str, version: str, value: str) -> None:
        if name not in names:
            return
        groups.setdefault((name, version), []).append((source, value))

    for pkg in baseline.packages:
        record("baseline", pkg.name, pkg.version, pkg.upstream_published_at)
    for pkg in catalog.packages:
        record("catalog", pkg.name, pkg.version, pkg.upstream_published_at)
    for name, candidate in candidates.items():
        record("candidate", name, candidate.version, candidate.upstream_published_at)
    return groups


def _revision_number(revision: str) -> int:
    """Return the numeric Debian revision, or fail closed."""
    if not revision.startswith("-") or not revision[1:].isdigit():
        raise ValueError(f"unusable Debian revision: {revision!r}")
    return int(revision[1:])


def _baseline_revision(entry: dict[str, object], baseline: Manifest) -> str:
    """The effective revision of one baseline manifest entry."""
    return str(entry.get("debian_revision") or baseline.debian_revision)


def build_plan(
    *,
    baseline_release_id: str | None,
    baseline_data: dict[str, object],
    catalog_data: dict[str, object],
    candidates: dict[str, Candidate],
    keep_blocked: bool = False,
    blocked: Mapping[str, str] | None = None,
    selected: str | Iterable[str] | None = None,
) -> UpdatePlan:
    """Compare discovered stable versions with the trusted baseline.

    The default stays strict: any package that cannot be planned aborts the run.
    With the explicit `keep_blocked` mode, a ValueError-limited per-package
    failure leaves that already-published package exactly at its trusted
    baseline entry and planning continues for the rest. `blocked` carries the
    per-package error details from discovery itself, keyed by package name.
    A package the baseline does not carry is never deferred, and a fresh-storage
    catalog fallback (`baseline_release_id` is None) is never a trusted
    baseline, so it cannot justify retaining anything.
    """
    selected_names: tuple[str, ...] | None = None
    selected_set: set[str] = set()
    if selected is not None:
        selected_names = selected_package_names(selected)
        selected_set = set(selected_names)
        if keep_blocked:
            raise ValueError(
                "a selected package refresh cannot be combined with keep_blocked"
            )
        if blocked:
            raise ValueError(
                "a selected package refresh cannot carry blocked candidates"
            )
        if baseline_release_id is None:
            raise ValueError(
                "a selected package refresh requires a trusted published baseline"
            )
        unselected = sorted(set(candidates) - selected_set)
        if unselected:
            raise ValueError(
                "candidates discovered for unselected package(s): "
                + ", ".join(unselected)
            )
    if not candidates:
        raise ValueError("no upstream candidates were discovered")
    data = copy.deepcopy(baseline_data)
    baseline = parse_baseline_manifest(baseline_data)
    catalog = parse_manifest(catalog_data)
    baseline_by_name = {pkg.name: pkg for pkg in baseline.packages}
    baseline_names = set(baseline_by_name)
    validated = baseline_names | {pkg.name for pkg in catalog.packages}
    if selected_names is not None:
        for name in selected_names:
            if name not in validated:
                raise ValueError(
                    f"selected package {name!r} has no entry in the trusted "
                    "baseline or catalog"
                )
    discovery_blocked = dict(blocked or {})
    raw_entries = data.get("packages")
    original_entries = (
        {
            str(entry.get("name")): copy.deepcopy(entry)
            for entry in raw_entries
            if isinstance(entry, dict)
        }
        if isinstance(raw_entries, list)
        else {}
    )
    catalog_for_merge = catalog_data
    if selected_names is not None:
        catalog_entries = catalog_data.get("packages")
        if not isinstance(catalog_entries, list):
            raise ValueError("manifest packages must be a list")
        catalog_for_merge = {
            **catalog_data,
            "packages": [
                copy.deepcopy(entry)
                for entry in catalog_entries
                if isinstance(entry, dict) and entry.get("name") in selected_set
            ],
        }
    packages = merge_catalog(data, catalog_for_merge)
    # Only a release that the trust chain restored identifies a published
    # baseline. A fresh-storage catalog fallback is not one, so it can never
    # justify retaining a package.
    deferral_allowed = keep_blocked and baseline_release_id is not None

    def plan_entries(entries: list[dict[str, object]]) -> tuple[
        list[str], dict[str, str], list[Deferred]
    ]:
        changed: list[str] = []
        versions: dict[str, str] = {}
        deferred: list[Deferred] = []

        def restore(entry: dict[str, object], name: str) -> None:
            original = original_entries.get(name)
            if original is None:
                raise ValueError(f"{name} has no trusted baseline entry to retain")
            entry.clear()
            entry.update(copy.deepcopy(original))

        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("manifest package entry must be an object")
            name = str(entry.get("name"))
            candidate = candidates.get(name)
            current = str(entry.get("version"))
            versions[name] = current
            if candidate is None:
                if selected_names is not None and name not in selected_set:
                    restore(entry, name)
                    continue
                detail = discovery_blocked.get(name)
                if deferral_allowed and name in baseline_names and detail is not None:
                    # Discard any merge_catalog date backfill: a retained package
                    # is the original baseline entry, not the merged one.
                    restore(entry, name)
                    deferred.append(Deferred(name, "discovery", detail, current))
                    continue
                if detail is not None:
                    raise ValueError(f"{name}: {detail}")
                raise ValueError(f"no stable upstream release discovered for {name}")
            if name not in validated:
                raise ValueError(f"manifest has no validated package entry for {name}")
            try:
                try:
                    candidate_version = version_key(candidate.version)
                except ValueError as exc:
                    raise _CandidateBlocked(
                        "candidate",
                        f"{name} candidate version {candidate.version!r} is invalid: {exc}",
                    ) from exc
                if candidate.upstream_published_at:
                    try:
                        check_published_at(
                            candidate.upstream_published_at, name=name
                        )
                    except ValueError as exc:
                        raise _CandidateBlocked("candidate", str(exc)) from exc
                current_version = version_key(current)
                if candidate_version < current_version:
                    raise _CandidateBlocked(
                        "downgrade",
                        f"{name} latest stable {candidate.version} is older than the "
                        f"published baseline {current}; refusing to downgrade an "
                        "immutable release",
                    )
                if candidate_version == current_version:
                    catalog_revision = (
                        debian_revision_for(name) or catalog.debian_revision
                    )
                    published_revision = _baseline_revision(entry, baseline)
                    try:
                        revision_change = _revision_number(
                            catalog_revision
                        ) - _revision_number(published_revision)
                    except ValueError as exc:
                        raise _CandidateBlocked("candidate", str(exc)) from exc
                    if revision_change < 0:
                        raise _CandidateBlocked(
                            "downgrade",
                            f"{name} {candidate.version}{catalog_revision} is older "
                            f"than the published {current}{published_revision}; "
                            "refusing to downgrade an immutable release",
                        )
                    if revision_change > 0:
                        # The upstream version is unchanged but the reviewed
                        # package revision advanced: rebuild both architectures
                        # under the new .deb filename.
                        try:
                            rebuilt = overlay_package(entry, candidate)
                            _validated_rebuilt(name, rebuilt, catalog=catalog)
                        except ValueError as exc:
                            raise _CandidateBlocked("candidate", str(exc)) from exc
                        entry.clear()
                        entry.update(rebuilt)
                        changed.append(name)
                        continue
                    try:
                        check_same_version_immutable(entry, candidate)
                    except ValueError as exc:
                        raise _CandidateBlocked("immutable", str(exc)) from exc
                    if not _published_at(entry) and candidate.upstream_published_at:
                        # The published release carries no instant yet: the candidate's
                        # known date backfills it without touching a single target.
                        entry["upstream_published_at"] = candidate.upstream_published_at
                    published = entry.get("targets")
                    if not isinstance(published, dict):
                        raise ValueError(f"{name} manifest entry has no targets object")
                    if any(arch not in published for arch in arches_for(name, candidate.version)):
                        # The same upstream version gained a reviewed architecture: the
                        # published targets keep their bytes and only the new one is
                        # built, so the package is changed without rewriting history.
                        try:
                            rebuilt = overlay_package(entry, candidate, preserve_targets=True)
                            _validated_rebuilt(name, rebuilt, catalog=catalog)
                        except ValueError as exc:
                            raise _CandidateBlocked("candidate", str(exc)) from exc
                        entry.clear()
                        entry.update(rebuilt)
                        changed.append(name)
                    elif name not in baseline_names:
                        # A new package already pinned at its latest stable release still
                        # has to be built: nothing published carries it yet.
                        changed.append(name)
                    continue
                try:
                    rebuilt = overlay_package(entry, candidate)
                    _validated_rebuilt(name, rebuilt, catalog=catalog)
                except ValueError as exc:
                    raise _CandidateBlocked("candidate", str(exc)) from exc
                published = baseline_by_name.get(name)
                if published is not None and origin_changed(name, published.version, candidate):
                    # The package moved to another upstream: its homepage and
                    # description come from the reviewed catalog, because the published
                    # entry still describes the release it replaces.
                    refresh_origin_metadata(rebuilt, name=name, catalog=catalog)
                entry.clear()
                entry.update(rebuilt)
                changed.append(name)
            except _CandidateBlocked as exc:
                if not (deferral_allowed and name in baseline_names):
                    raise ValueError(str(exc)) from exc
                # Overlay or date mutation is discarded: the deferred package keeps
                # the exact original baseline entry, never a partially updated one.
                restore(entry, name)
                deferred.append(Deferred(name, exc.stage, str(exc), current))
        if deferred and "dotnet" in baseline_names:
            planned = {str(entry["name"]): entry for entry in entries}
            retained = {item.name for item in deferred}
            target = dotnet_channel("dotnet", str(planned["dotnet"]["version"]))
            published = dotnet_channel("dotnet", versions["dotnet"])
            for name, partner in (
                ("dotnet", f"dotnet-sdk-{target}"),
                (f"dotnet-sdk-{published}", "dotnet"),
            ):
                if partner in retained and name in changed:
                    restore(planned[name], name)
                    changed.remove(name)
                    retained.add(name)
                    deferred.append(Deferred(
                        name, "candidate", f"matching {partner} was deferred", versions[name]
                    ))
        return changed, versions, deferred

    deferred_names: set[str] = set()
    if deferral_allowed:
        # Probe on a copy first: the global date merge must exclude a retained
        # candidate's own metadata before any committed entry is touched.
        _, _, probe_deferred = plan_entries(copy.deepcopy(packages))
        deferred_names = {item.name for item in probe_deferred}
    # All three inputs are still distinct here, so every equality the contract
    # requires is checked before any of them is merged away. A deferred
    # candidate's own metadata never participates in the global date merge, but
    # the baseline/catalog agreement for it stays global.
    date_candidates = {
        name: candidate
        for name, candidate in candidates.items()
        if name not in deferred_names
    }
    date_names = selected_set if selected_names is not None else validated
    for (name, version), known in sorted(
        known_dates_by_version(baseline, catalog, date_candidates, names=date_names).items()
    ):
        check_known_same_version_dates(name, version, *known)
    changed, versions, deferred = plan_entries(packages)
    data["packages"] = packages
    baseline_dates = {pkg.name: pkg.upstream_published_at for pkg in baseline.packages}
    rebuilt_names = set(changed)
    metadata_changed = tuple(
        sorted(
            str(entry.get("name"))
            for entry in packages
            if isinstance(entry, dict)
            and str(entry.get("name")) not in rebuilt_names
            and _published_at(entry) != baseline_dates.get(str(entry.get("name")), "")
        )
    )
    return UpdatePlan(
        baseline_release_id=baseline_release_id,
        baseline_manifest=baseline,
        manifest_data=data,
        manifest=parse_manifest(data),
        changed=tuple(sorted(changed)),
        versions=versions,
        metadata_changed=metadata_changed,
        deferred=tuple(sorted(deferred, key=lambda item: item.name)),
    )
