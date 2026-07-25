"""Reconcile scraped, manual, and previously published catalogue entries."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import normaliser


@dataclass(frozen=True)
class RunScope:
    """The DittoBase source-key range refreshed by a run."""

    full: bool
    roots: tuple[str, ...] = ()

    def contains(self, source_key: str | None) -> bool:
        if self.full:
            return True
        if not source_key:
            return False
        slug = source_key.split(":", 1)[0]
        return any(slug == root or slug.startswith(root + "-") for root in self.roots)


@dataclass
class ChangeSummary:
    previous_catalogue_entries: int = 0
    scraped_entries: int = 0
    manual_entries: int = 0
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    retained_missing: list[str] = field(default_factory=list)
    scoped_preserved: list[str] = field(default_factory=list)
    duplicate_conflicts: list[str] = field(default_factory=list)
    validation_failures: int = 0
    final_catalogue_size: int = 0


@dataclass
class ReconciliationResult:
    entries: list[dict[str, Any]]
    summary: ChangeSummary
    errors: list[str]


def load_previous_catalogue(
    path: Path,
    require_existing: bool = False,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Load a published catalogue; a missing file is an empty baseline."""
    if not path.exists():
        if require_existing:
            return [], [
                "Scoped runs require an existing complete catalogue at "
                f"'{path}'. Seed the output directory by copying the published "
                "pokemon.json and idRegistry.json, or run --all against that "
                "directory first."
            ]
        return [], []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], [f"Could not load previous catalogue '{path}': {exc}"]
    entries = payload.get("pokemon") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        return [], [f"Previous catalogue '{path}' must contain a 'pokemon' array."]
    if not all(isinstance(entry, dict) for entry in entries):
        return [], [f"Previous catalogue '{path}' contains a non-object entry."]
    if require_existing and not entries:
        return [], [
            "Scoped runs require a non-empty complete catalogue at "
            f"'{path}'. Seed the output directory by copying the published "
            "pokemon.json and idRegistry.json, or run --all against that "
            "directory first."
        ]
    return entries, []


def validate_previous_registry_mappings(
    previous_entries: list[dict[str, Any]],
    id_registry: dict[str, str],
) -> list[str]:
    """Require exactly one registry source key for every published entry ID."""
    sources_by_id: dict[str, list[str]] = {}
    for source_key, entry_id in id_registry.items():
        if isinstance(source_key, str) and isinstance(entry_id, str):
            sources_by_id.setdefault(entry_id, []).append(source_key)

    errors: list[str] = []
    for entry in previous_entries:
        entry_id = entry.get("id")
        if not isinstance(entry_id, str):
            continue
        source_keys = sources_by_id.get(entry_id, [])
        if not source_keys:
            errors.append(
                f"Previous catalogue entry '{entry_id}' has no registry mapping. "
                "Every published entry must have exactly one source key before "
                "reconciliation."
            )
        elif len(source_keys) > 1:
            errors.append(
                f"Previous catalogue entry '{entry_id}' has ambiguous registry "
                f"mappings: {sorted(source_keys)}. Every published entry must "
                "have exactly one source key before reconciliation."
            )
    return errors


def load_manual_entries(
    path: Path, id_registry: dict[str, str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Load complete manual entries and allocate/reuse their IDs."""
    errors: list[str] = []
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [f"Manual catalogue file not found: '{path}'."]
    except (OSError, json.JSONDecodeError) as exc:
        return [], [f"Could not load manual catalogue file '{path}': {exc}"]
    if not isinstance(records, list):
        return [], [f"Manual catalogue file '{path}' must contain a JSON array."]

    entries: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        label = f"manualEntries[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{label} must be an object.")
            continue
        source_key = record.get("sourceKey")
        candidate_id = record.get("id")
        if not isinstance(source_key, str) or not source_key.strip():
            errors.append(f"{label} requires a non-empty string 'sourceKey'.")
            continue
        if not source_key.startswith("manual:"):
            errors.append(f"{label} sourceKey must start with 'manual:'.")
            continue
        if not isinstance(candidate_id, str) or not candidate_id:
            errors.append(f"{label} requires a non-empty string 'id'.")
            continue

        entry = copy.deepcopy(record)
        entry.pop("sourceKey", None)
        entry["id"] = normaliser.assign_id(source_key, candidate_id, id_registry)
        entry["_source_key"] = source_key
        entry["_source_type"] = "manual"
        entries.append(entry)
    return entries, errors


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in entry.items() if not key.startswith("_")}


def _registry_sources_by_id(
    id_registry: dict[str, str],
) -> tuple[dict[str, str], list[str]]:
    by_id: dict[str, str] = {}
    errors: list[str] = []
    for source_key, entry_id in id_registry.items():
        if entry_id in by_id and by_id[entry_id] != source_key:
            errors.append(
                f"Registry ID '{entry_id}' is assigned to both "
                f"'{by_id[entry_id]}' and '{source_key}'."
            )
        else:
            by_id[entry_id] = source_key
    return by_id, errors


def reconcile(
    scraped_entries: list[dict[str, Any]],
    previous_entries: list[dict[str, Any]],
    manual_entries: list[dict[str, Any]],
    id_registry: dict[str, str],
    scope: RunScope,
) -> ReconciliationResult:
    """Build the complete next catalogue without implicit deletion."""
    summary = ChangeSummary(
        previous_catalogue_entries=len(previous_entries),
        scraped_entries=len(scraped_entries),
        manual_entries=len(manual_entries),
    )
    errors: list[str] = []
    source_by_id, registry_errors = _registry_sources_by_id(id_registry)
    errors.extend(registry_errors)
    summary.duplicate_conflicts.extend(registry_errors)
    previous_by_id = {
        entry.get("id"): entry
        for entry in previous_entries
        if isinstance(entry.get("id"), str)
    }

    candidates = [copy.deepcopy(e) for e in scraped_entries + manual_entries]
    seen_sources: dict[str, str] = {}
    seen_ids: dict[str, str] = {}
    for entry in candidates:
        entry_id = entry.get("id")
        source_key = entry.get("_source_key")
        source_label = source_key or f"id:{entry_id}"
        if not isinstance(source_key, str) or not source_key:
            errors.append(f"[{entry_id}] Reconciled source entry is missing _source_key.")
        elif source_key in seen_sources:
            conflict = (
                f"Duplicate source key '{source_key}' on IDs "
                f"'{seen_sources[source_key]}' and '{entry_id}'."
            )
            errors.append(conflict)
            summary.duplicate_conflicts.append(conflict)
        else:
            seen_sources[source_key] = str(entry_id)
        if isinstance(entry_id, str) and entry_id in seen_ids:
            conflict = (
                f"Cross-source duplicate ID '{entry_id}' from "
                f"'{seen_ids[entry_id]}' and '{source_label}'."
            )
            errors.append(conflict)
            summary.duplicate_conflicts.append(conflict)
        elif isinstance(entry_id, str):
            seen_ids[entry_id] = str(source_label)

        previous = previous_by_id.get(entry_id)
        if previous is None:
            summary.added.append(str(entry_id))
        elif _public(previous) == _public(entry):
            summary.unchanged.append(str(entry_id))
        else:
            summary.updated.append(str(entry_id))

    refreshed_sources = {
        entry.get("_source_key")
        for entry in candidates
        if isinstance(entry.get("_source_key"), str)
    }
    candidate_ids = {
        entry.get("id") for entry in candidates if isinstance(entry.get("id"), str)
    }
    for previous in previous_entries:
        entry_id = previous.get("id")
        if not isinstance(entry_id, str) or entry_id in candidate_ids:
            continue
        source_key = source_by_id.get(entry_id)
        if source_key in refreshed_sources:
            continue
        retained = copy.deepcopy(previous)
        if source_key:
            retained["_source_key"] = source_key
        retained["_source_type"] = (
            "manual" if source_key and source_key.startswith("manual:") else "retained"
        )
        candidates.append(retained)
        if scope.contains(source_key):
            summary.retained_missing.append(entry_id)
        else:
            summary.scoped_preserved.append(entry_id)

    candidates.sort(key=lambda entry: str(entry.get("id", "")))
    summary.final_catalogue_size = len(candidates)
    return ReconciliationResult(candidates, summary, errors)


def meaningful_catalogue_changed(
    previous_entries: list[dict[str, Any]], next_entries: list[dict[str, Any]]
) -> bool:
    """Compare meaningful catalogue content, excluding run/internal metadata."""
    previous = sorted((_public(e) for e in previous_entries), key=lambda e: str(e.get("id")))
    next_catalogue = sorted((_public(e) for e in next_entries), key=lambda e: str(e.get("id")))
    return previous != next_catalogue
