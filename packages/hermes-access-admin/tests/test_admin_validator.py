from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from hermes_access_admin.app import build_offline_validator
from hermes_access_admin.services.validator import (
    validate_manifest,
    validate_policies,
    validate_snapshot,
)
from hermes_access_client.domain.hermes_schema import merged_schema
from hermes_access_client.domain.manifest import Manifest, parse_manifest
from hermes_access_client.domain.refs import EntityRef
from hermes_access_client.domain.snapshot import PolicyText

Make = Callable[..., Manifest]
Feature = Callable[[str, str, str], dict[str, object]]


def _codes(report: object) -> list[tuple[str, str | None]]:
    return [(i.code, i.subject) for i in report.issues]  # pyright: ignore[reportAttributeAccessIssue,reportUnknownVariableType,reportUnknownMemberType]


def test_valid_manifest_with_passing_test_has_no_issues(make_manifest: Make, feature_test: Feature) -> None:
    manifest = make_manifest(tests=[feature_test("bob-denied", "bob@example.com", "deny")])
    assert validate_manifest(manifest).issues == ()


def test_hermes_namespace_is_reserved(make_manifest: Make) -> None:
    manifest = parse_manifest({"app": "evil", "namespace": "Hermes", "schema": "namespace Hermes {}"})
    report = validate_manifest(manifest)
    assert not report.ok
    assert "reserved" in report.messages()


def test_foreign_namespace_of_another_registered_app_is_refused(make_manifest: Make) -> None:
    other = parse_manifest(
        {"app": "other-app", "namespace": "ExampleApp", "schema": "namespace ExampleApp {}"}
    )
    report = validate_manifest(make_manifest(), registered=(other,))
    assert ("namespace", "example-app") in _codes(report)
    assert "other-app" in report.messages()


def test_fragment_declaring_another_namespace_is_refused(make_manifest: Make) -> None:
    schema = "namespace ExampleApp {}\nnamespace Sneaky { entity Thing; }\n"
    report = validate_manifest(make_manifest(schema=schema))
    assert "Sneaky" in report.messages()


def test_fragment_with_top_level_declarations_is_refused(make_manifest: Make) -> None:
    report = validate_manifest(make_manifest(schema="namespace ExampleApp {}\nentity Loose;\n"))
    assert "outside namespace" in report.messages()


def test_unknown_attribute_in_default_policy_names_the_policy(make_manifest: Make) -> None:
    manifest = parse_manifest(
        {
            "app": "example-app",
            "namespace": "ExampleApp",
            "schema": "namespace ExampleApp {}",
            "default_policies": [
                {
                    "id": "bad-attr",
                    "text": "permit(principal, action, resource is Hermes::Profile) when { resource.nope };",
                }
            ],
        }
    )
    report = validate_manifest(manifest)
    assert ("policy", "bad-attr") in _codes(report)


def test_default_policy_naming_another_namespace_is_refused() -> None:
    manifest = parse_manifest(
        {
            "app": "example-app",
            "namespace": "ExampleApp",
            "schema": "namespace ExampleApp {}",
            "default_policies": [
                {"id": "peek", "text": 'permit(principal, action == Other::Action::"x", resource);'}
            ],
        }
    )
    assert "Other" in validate_manifest(manifest).messages()


def test_failing_manifest_test_is_reported_by_name(make_manifest: Make, feature_test: Feature) -> None:
    manifest = make_manifest(tests=[feature_test("bob-allowed", "bob@example.com", "allow")])
    report = validate_manifest(manifest)
    assert ("test", "bob-allowed") in _codes(report)
    assert "expected allow" in report.messages()


def test_duplicate_test_names_and_bad_uids_are_reported(make_manifest: Make, feature_test: Feature) -> None:
    bad = {**feature_test("dup", "bob@example.com", "deny"), "action": "not-a-uid"}
    report = validate_manifest(make_manifest(tests=[feature_test("dup", "bob@example.com", "deny"), bad]))
    assert ("test", "dup") in _codes(report)


def test_unknown_resources_are_warnings_when_an_inventory_is_given(
    make_manifest: Make, feature_test: Feature
) -> None:
    manifest = make_manifest(tests=[feature_test("bob-denied", "bob@example.com", "deny")])
    known = frozenset({EntityRef("Hermes::Profile", "household")})
    report = validate_manifest(manifest, known=known)
    assert report.ok
    assert [w.code for w in report.warnings] == ["unknown-resource"]


def test_validate_policies_flags_bad_text_and_unknown_attribute() -> None:
    schema = merged_schema()
    good = PolicyText(id="ok", text="permit(principal, action, resource);")
    bad_attr = PolicyText(
        id="attr",
        text='permit(principal, action, resource is Hermes::Profile) when { resource.nope == "x" };',
    )
    bad_text = PolicyText(id="syntax", text="permit(principal action resource")
    assert validate_policies([good], schema).ok
    assert ("policy", "attr") in _codes(validate_policies([bad_attr], schema))
    assert ("policy", "syntax") in _codes(validate_policies([bad_text], schema))


def test_validate_snapshot_accepts_a_published_file_and_names_a_broken_one(tmp_path: Path) -> None:
    good = tmp_path / "good.json"
    good.write_text(
        '{"v": 1, "generation": 1, "published_at": "2026-01-01T00:00:00Z", "schema": '
        + __import__("json").dumps(merged_schema())
        + "}"
    )
    assert validate_snapshot(good).ok
    bad = tmp_path / "bad.json"
    bad.write_text('{"v": 2, "generation": 1}')
    assert "newer" in validate_snapshot(bad).messages()
    assert not validate_snapshot(tmp_path / "missing.json").ok


def test_offline_builder_validates_without_a_store(make_manifest: Make, feature_test: Feature) -> None:
    validator = build_offline_validator()
    manifest = make_manifest(tests=[feature_test("bob-denied", "bob@example.com", "deny")])
    assert validator.manifest(manifest).ok
    pytest.importorskip("cedarpy")
