"""Widget values that the wildcard queue handler saves with the workflow.

    python -m pytest -q --rootdir=tests --confcutdir=tests tests/test_wildcard_saved_values.py
"""
import ast
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

SERVER = Path(__file__).resolve().parents[1] / "modules" / "impact" / "impact_server.py"


def expand(text, seed, *_):
    return text.replace("__positions__", f"standing {seed}")


@pytest.fixture
def populate():
    names = {"find_input_value", "_constant_text", "onprompt_populate_wildcards"}
    tree = ast.parse(SERVER.read_text(encoding="utf-8"))
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = {
        "impact": SimpleNamespace(wildcards=SimpleNamespace(
            is_static_text=lambda text: "__" not in text, process=expand, process_with_provenance=lambda *args: (expand(*args), "{}"))),
        "logging": logging,
        "PromptServer": SimpleNamespace(instance=SimpleNamespace(send_sync=lambda *_: None)),
    }
    exec(compile(tree, str(SERVER), "exec"), namespace)
    return namespace["onprompt_populate_wildcards"]


def queue(populate, node_type, node):
    populate({
        "prompt": {"5": {"class_type": node_type, "inputs": {
            "wildcard_text": "a __positions__", "populated_text": "previous", "mode": "populate", "seed": 21}}},
        "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node]}}},
    })
    return node


@pytest.mark.parametrize("node_type", ["ImpactWildcardEncode", "ImpactWildcardProcessor"])
def test_saved_named_and_positional_values_agree(populate, node_type):
    selectors = ["LoRA", "Wildcard"] if node_type == "ImpactWildcardEncode" else []
    node = queue(populate, node_type, {
        "id": 5, "type": node_type, "properties": {},
        "widgets_values": ["a __positions__", "previous", "populate", *selectors, 21],
        "widgets_values_named": {"wildcard_text": "a __positions__", "populated_text": "previous",
                                 "mode": "populate", "seed": 21},
    })

    assert node["widgets_values"] == ["a __positions__", "a standing 21", "reproduce", *selectors, 21]
    assert list(node["widgets_values_named"].values()) == ["a __positions__", "a standing 21", "reproduce", 21]


def test_workflow_without_named_values(populate):
    node = queue(populate, "ImpactWildcardProcessor", {
        "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
        "widgets_values": ["a __positions__", "previous", "populate", 21],
    })

    assert node["widgets_values"][1:3] == ["a standing 21", "reproduce"]
    assert "widgets_values_named" not in node


@pytest.mark.parametrize("override", [
    {"widgets_values": values} for values in (
        None, [], ["template"], ["template", "old"], ["template", "old", "populate"], {}, {"1": "old"}, "abc",
        ["template", 3, "populate", 21], ["template", "old", "unknown", 21])
] + [
    {"widgets_values_named": named} for named in (
        None, [], "bad", {"mode": "fixed"}, {"wildcard_text": "different"}, {"populated_text": []})
] + [{"type": "Other"}, {"properties": None}])
def test_invalid_saved_node_is_unchanged(populate, override):
    from copy import deepcopy

    node = {"id": 5, "type": "ImpactWildcardProcessor", "properties": {"other": 1},
            "widgets_values": ["template", "old", "populate", 21],
            "widgets_values_named": {"mode": "populate"}, **override}
    before = deepcopy(node)
    queue(populate, "ImpactWildcardProcessor", node)
    assert node == before


@pytest.mark.parametrize("named", [{}, {"mode": "populate"}, {"populated_text": "old", "seed": 21}])
def test_partial_map_updates_only_owned_fields(populate, named):
    expected = {**named, "populated_text": "a standing 21", "mode": "reproduce"}
    node = queue(populate, "ImpactWildcardProcessor", {
        "id": 5, "widgets_values": ["template", "old", "populate", 21], "widgets_values_named": named,
    })
    assert node["widgets_values_named"] == expected
    assert node["widgets_values"][1:3] == ["a standing 21", "reproduce"]


@pytest.mark.parametrize("size", [4, 5])
@pytest.mark.parametrize("named", [True, False])
def test_short_encode_does_not_commit_text_or_record(populate, size, named):
    from copy import deepcopy
    node = {"id": 5, "type": "ImpactWildcardEncode",
            "widgets_values": ["template", "old", "populate", "LoRA", "Wildcard"][:size]}
    if named:
        node["widgets_values_named"] = {"mode": "populate"}
    before = deepcopy(node)
    queue(populate, "ImpactWildcardEncode", node)
    assert node == before


@pytest.mark.parametrize("tail", [[], ["LoRA"], ["LoRA", 21]])
def test_historical_boolean_encode(populate, tail):
    node = {"id": 5, "type": "ImpactWildcardEncode", "widgets_values": ["template", "old", True, *tail]}
    queue(populate, "ImpactWildcardEncode", node)
    assert node["widgets_values"] == ["template", "a standing 21", "reproduce", *tail]
