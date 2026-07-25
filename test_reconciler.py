import json
import tempfile
import unittest
from pathlib import Path

import exporter
import normaliser
import reconciler
import validator


def entry(entry_id: str, display_name: str | None = None) -> dict:
    name = display_name or entry_id.replace("_", " ").title()
    return {
        "id": entry_id,
        "displayName": name,
        "family": {"id": "test", "name": "Test"},
        "species": "Test",
        "pokedexNumber": 1,
        "form": None,
        "regionalForm": None,
        "costume": None,
        "battleForm": None,
        "background": None,
        "status": "Released",
        "shinyAvailable": False,
        "spriteUrl": "https://example.test/sprite.png",
        "backgroundUrl": None,
        "tags": [],
    }


def sourced(entry_id: str, source_key: str, display_name: str | None = None) -> dict:
    value = entry(entry_id, display_name)
    value["_source_key"] = source_key
    value["_source_type"] = "dittobase"
    return value


class ReconcilerTests(unittest.TestCase):
    def test_scoped_run_requires_existing_catalogue(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            entries, errors = reconciler.load_previous_catalogue(
                Path(folder) / "pokemon.json",
                require_existing=True,
            )
        self.assertEqual([], entries)
        self.assertTrue(any("run --all" in error for error in errors))

    def test_previous_entry_requires_registry_mapping(self) -> None:
        errors = reconciler.validate_previous_registry_mappings(
            [entry("published")], {}
        )
        self.assertTrue(any("no registry mapping" in error for error in errors))

    def test_previous_entry_rejects_ambiguous_registry_mapping(self) -> None:
        errors = reconciler.validate_previous_registry_mappings(
            [entry("published")],
            {"source-a": "published", "source-b": "published"},
        )
        self.assertTrue(any("ambiguous registry mappings" in error for error in errors))

    def test_new_scraped_pokemon(self) -> None:
        result = reconciler.reconcile(
            [sourced("new", "new")], [], [], {"new": "new"},
            reconciler.RunScope(full=True),
        )
        self.assertEqual(["new"], result.summary.added)
        self.assertEqual(1, result.summary.final_catalogue_size)

    def test_updated_scraped_pokemon(self) -> None:
        previous = [entry("test", "Old Name")]
        current = [sourced("test", "test", "New Name")]
        result = reconciler.reconcile(
            current, previous, [], {"test": "test"}, reconciler.RunScope(full=True)
        )
        self.assertEqual(["test"], result.summary.updated)
        self.assertEqual("New Name", result.entries[0]["displayName"])

    def test_retained_missing_pokemon(self) -> None:
        previous = [entry("missing")]
        result = reconciler.reconcile(
            [], previous, [], {"missing": "missing"}, reconciler.RunScope(full=True)
        )
        self.assertEqual(["missing"], result.summary.retained_missing)
        self.assertEqual("missing", result.entries[0]["id"])

    def test_manual_entry_is_allocated_and_included(self) -> None:
        registry: dict[str, str] = {}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manual.json"
            record = entry("wailmer_dynamax", "Dynamax Wailmer")
            record["sourceKey"] = "manual:wailmer-dynamax"
            path.write_text(json.dumps([record]), encoding="utf-8")
            manual, errors = reconciler.load_manual_entries(path, registry)
        self.assertEqual([], errors)
        self.assertEqual("wailmer_dynamax", registry["manual:wailmer-dynamax"])
        result = reconciler.reconcile(
            [], [], manual, registry, reconciler.RunScope(full=True)
        )
        self.assertEqual(1, result.summary.manual_entries)

    def test_duplicate_ids_are_cross_source_conflicts(self) -> None:
        scraped = [sourced("same", "ditto-slug")]
        manual = sourced("same", "manual:same")
        manual["_source_type"] = "manual"
        result = reconciler.reconcile(
            scraped, [], [manual],
            {"ditto-slug": "same", "manual:same": "same"},
            reconciler.RunScope(full=True),
        )
        self.assertTrue(result.summary.duplicate_conflicts)
        self.assertTrue(any("duplicate ID" in error for error in result.errors))

    def test_malformed_manual_entries(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manual.json"
            path.write_text(json.dumps([{"id": "missing_source"}]), encoding="utf-8")
            manual, errors = reconciler.load_manual_entries(path, {})
        self.assertEqual([], manual)
        self.assertTrue(any("sourceKey" in error for error in errors))

    def test_scoped_run_preserves_entries_outside_scope(self) -> None:
        previous = [entry("pikachu"), entry("bulbasaur")]
        result = reconciler.reconcile(
            [sourced("pikachu", "pikachu")],
            previous,
            [],
            {"pikachu": "pikachu", "bulbasaur": "bulbasaur"},
            reconciler.RunScope(full=False, roots=("pikachu",)),
        )
        self.assertEqual(["bulbasaur"], result.summary.scoped_preserved)
        self.assertEqual({"pikachu", "bulbasaur"}, {e["id"] for e in result.entries})

    def test_unchanged_run(self) -> None:
        previous = [entry("same")]
        current = [sourced("same", "same")]
        self.assertFalse(reconciler.meaningful_catalogue_changed(previous, current))
        result = reconciler.reconcile(
            current, previous, [], {"same": "same"}, reconciler.RunScope(full=True)
        )
        self.assertEqual(["same"], result.summary.unchanged)

    def test_unchanged_export_leaves_catalogue_and_registry_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            pokemon = output / "pokemon.json"
            registry = output / "idRegistry.json"
            pokemon.write_text("original catalogue", encoding="utf-8")
            registry.write_text("original registry", encoding="utf-8")
            exporter.export(
                entries=[entry("same")],
                id_registry={"same": "same"},
                validation_errors=[],
                validation_warnings=[],
                generator_warnings=[],
                families=["test"],
                output_dir=output,
                write_catalogue=False,
                change_summary=reconciler.ChangeSummary(final_catalogue_size=1),
            )
            self.assertEqual("original catalogue", pokemon.read_text(encoding="utf-8"))
            self.assertEqual("original registry", registry.read_text(encoding="utf-8"))
            self.assertTrue((output / "validation-report.md").exists())

    def test_registry_mapping_is_immutable(self) -> None:
        registry = {"source": "old-id"}
        allocated = normaliser.assign_id("source", "new_id", registry)
        self.assertEqual("old-id", allocated)
        self.assertEqual({"source": "old-id"}, registry)
        errors = validator.validate_registry(registry)
        self.assertTrue(any("explicit ID migration" in error for error in errors))

    def test_validation_failure_stops_export(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            sentinel = output / "pokemon.json"
            sentinel.write_text("unchanged", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                exporter.export(
                    entries=[],
                    id_registry={},
                    validation_errors=["failure"],
                    validation_warnings=[],
                    generator_warnings=[],
                    families=["test"],
                    output_dir=output,
                )
            self.assertEqual("unchanged", sentinel.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
