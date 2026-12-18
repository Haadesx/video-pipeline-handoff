"""G4 module A — scene-spec validation.

The spec is rejected *before* any render is attempted, and every rejection names
the scene it came from. The JSON Schema file is the published contract; the
component map below only adds the checks JSON Schema cannot express (series
counts agreeing, edge endpoints resolving).
"""

from __future__ import annotations

import copy
import json

import pytest

from videofactory.render import spec as scenes
from render_fixtures import chart_props, flow_props, kinetic_props, spec_document


def mutated(mutate) -> dict:
    document = copy.deepcopy(spec_document())
    mutate(document)
    return document


# --- happy path -----------------------------------------------------------


def test_valid_spec_is_accepted():
    document = scenes.validate_scene_spec(spec_document())
    assert [item["id"] for item in document["scenes"]] == ["scene-01", "scene-02", "scene-03"]
    assert document["scenes"][2]["extras"][0]["component"] == "KineticText"


def test_valid_spec_roundtrips_through_a_file(tmp_path):
    path = tmp_path / "scenes.json"
    path.write_text(json.dumps(spec_document()), encoding="utf-8")
    assert scenes.load_scene_spec(path)["episode"] == "g4-fixture"


def test_component_registry_lists_exactly_the_five_components():
    assert scenes.COMPONENTS == (
        "TerminalPanel",
        "MetricLineChart",
        "FlowDiagram",
        "KineticText",
    )
    assert "CaptionOverlay" in scenes.LAYERS


# --- unknown / missing ----------------------------------------------------


def test_unknown_component_is_rejected_with_the_scene_id():
    document = mutated(lambda doc: doc["scenes"][0].update(component="BarChart"))
    with pytest.raises(scenes.UnknownComponent) as excinfo:
        scenes.validate_scene_spec(document)
    message = str(excinfo.value)
    assert "scene-01" in message
    assert "BarChart" in message
    assert excinfo.value.scene_id == "scene-01"


def test_missing_required_prop_names_the_scene_and_the_key():
    document = mutated(lambda doc: doc["scenes"][1]["props"].pop("series"))
    with pytest.raises(scenes.MissingProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert excinfo.value.key == "series"
    assert excinfo.value.scene_id == "scene-02"
    assert excinfo.value.component == "MetricLineChart"
    message = str(excinfo.value)
    assert "scene-02" in message and "'series'" in message


def test_missing_counter_is_rejected_for_the_terminal():
    document = mutated(lambda doc: doc["scenes"][0]["props"].pop("counter"))
    with pytest.raises(scenes.MissingProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert (excinfo.value.scene_id, excinfo.value.key) == ("scene-01", "counter")


def test_missing_narration_is_rejected():
    document = mutated(lambda doc: doc["scenes"][0].pop("narration"))
    with pytest.raises(scenes.SpecError) as excinfo:
        scenes.validate_scene_spec(document)
    assert "narration" in str(excinfo.value)


# --- component semantics --------------------------------------------------


@pytest.mark.parametrize("count", [0, 1, 3])
def test_metric_chart_requires_exactly_two_series(count):
    def mutate(doc):
        base = chart_props()["series"]
        doc["scenes"][1]["props"]["series"] = (base * 3)[:count]

    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert "exactly 2 series" in str(excinfo.value)


def test_metric_chart_requires_equal_point_counts():
    def mutate(doc):
        doc["scenes"][1]["props"]["series"][1]["points"] = [1.0, 1.1]

    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert "point counts" in str(excinfo.value)


def test_metric_chart_note_is_required():
    document = mutated(lambda doc: doc["scenes"][1]["props"].pop("note"))
    with pytest.raises(scenes.MissingProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert excinfo.value.key == "note"


def test_flow_edge_to_unknown_node_is_rejected():
    def mutate(doc):
        doc["scenes"][2]["props"]["edges"].append(
            {"from": "spend", "to": "nowhere", "label": "lost"}
        )

    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    message = str(excinfo.value)
    assert "scene-03" in message
    assert "nowhere" in message
    assert "unknown node" in message


def test_flow_edge_from_unknown_node_is_rejected():
    def mutate(doc):
        doc["scenes"][2]["props"]["edges"][0]["from"] = "ghost"

    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert "ghost" in str(excinfo.value)


def test_flow_requires_between_three_and_five_nodes():
    def mutate(doc):
        props = doc["scenes"][2]["props"]
        props["nodes"] = props["nodes"][:2]
        props["edges"] = props["edges"][:1]

    with pytest.raises(scenes.InvalidProp):
        scenes.validate_scene_spec(mutated(mutate))


def test_kinetic_text_requires_one_to_three_lines():
    def mutate(doc):
        doc["scenes"].append(
            {
                "id": "scene-04",
                "component": "KineticText",
                "narration": "narration/scene-04.txt",
                "props": {"lines": ["a", "b", "c", "d"]},
            }
        )

    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert "scene-04" in str(excinfo.value)


def test_terminal_line_kind_must_be_in_the_enum():
    document = mutated(lambda doc: doc["scenes"][0]["props"]["lines"][0].update(kind="panic"))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "panic" in str(excinfo.value)


# --- extras ---------------------------------------------------------------


def test_extra_with_unknown_component_names_the_extra_index():
    def mutate(doc):
        doc["scenes"][2]["extras"] = [{"component": "Sparkline", "props": {}}]

    with pytest.raises(scenes.UnknownComponent) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert excinfo.value.extra_index == 0
    assert excinfo.value.scene_id == "scene-03"
    assert "extra[0]" in str(excinfo.value)


def test_extra_missing_prop_names_the_extra_index_and_key():
    def mutate(doc):
        doc["scenes"][2]["extras"] = [{"component": "KineticText", "props": {"lines": []}}]

    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert "extra[0]" in str(excinfo.value)


def test_extra_with_a_missing_required_key_is_typed():
    def mutate(doc):
        doc["scenes"][2]["extras"] = [{"component": "KineticText", "props": {}}]

    with pytest.raises(scenes.MissingProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert excinfo.value.key == "lines"
    assert excinfo.value.extra_index == 0
    assert "scene-03" in str(excinfo.value)


def test_extras_must_be_a_list():
    document = mutated(lambda doc: doc["scenes"][2].update(extras={"component": "KineticText"}))
    with pytest.raises(scenes.SpecError):
        scenes.validate_scene_spec(document)


def test_primary_component_and_extra_may_not_repeat():
    def mutate(doc):
        doc["scenes"][2]["extras"] = [{"component": "FlowDiagram", "props": flow_props()}]

    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert "already the primary" in str(excinfo.value)


# --- envelope -------------------------------------------------------------


@pytest.mark.parametrize(
    "mutate",
    [
        lambda doc: doc.pop("episode"),
        lambda doc: doc.update(schema=2),
        lambda doc: doc.update(aspect="4:3"),
        lambda doc: doc.update(fps=0),
        lambda doc: doc.update(scenes=[]),
    ],
)
def test_envelope_violations_are_rejected(mutate):
    with pytest.raises(scenes.SpecError):
        scenes.validate_scene_spec(mutated(mutate))


def test_duplicate_scene_ids_are_rejected():
    def mutate(doc):
        doc["scenes"][1]["id"] = "scene-01"

    with pytest.raises(scenes.SpecError) as excinfo:
        scenes.validate_scene_spec(mutated(mutate))
    assert "duplicate" in str(excinfo.value).lower()


def test_unknown_top_level_key_is_rejected():
    document = mutated(lambda doc: doc.update(extra_key=1))
    with pytest.raises(scenes.SpecError):
        scenes.validate_scene_spec(document)


# --- schema file parity ---------------------------------------------------


def test_schema_file_declares_every_component_props():
    schema = scenes.load_scene_schema()
    for component, key in scenes.PROP_DEFS.items():
        assert key in schema["$defs"], f"{key} missing from schemas/scenes.schema.json"
        assert schema["$defs"][key].get("required"), f"{key} declares no required props"
    assert set(scenes.PROP_DEFS) == set(scenes.COMPONENTS)


def test_schema_file_is_the_authority_for_required_keys():
    """Every required key in the schema file is enforced, and vice versa."""
    schema = scenes.load_scene_schema()
    for component, key in scenes.PROP_DEFS.items():
        declared = set(schema["$defs"][key]["required"])
        assert declared == set(scenes.REQUIRED[component]), component
    # and a document missing one of them is rejected by the real validator
    document = copy.deepcopy(spec_document())
    missing = sorted(scenes.REQUIRED["MetricLineChart"])[0]
    document["scenes"][1]["props"].pop(missing)
    with pytest.raises(scenes.MissingProp):
        scenes.validate_scene_spec(document)


def test_schema_file_is_valid_json_with_defs():
    schema = scenes.load_scene_schema()
    assert schema["$schema"].startswith("https://json-schema.org/")
    assert schema["type"] == "object"
    assert schema["$defs"]["scene"]["required"] == ["id", "component", "narration", "props"]
