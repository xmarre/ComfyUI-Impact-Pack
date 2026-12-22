"""Wildcard expansion provenance (modules/impact/wildcards.py).

Runs the real wildcard engine with stubbed ComfyUI modules:

    python -m pytest -q tests/test_wildcard_provenance.py
"""
from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
import random
import sys
import types
from unittest.mock import patch

import numpy.random  # noqa: F401 - keep native modules loaded across the isolated import
import pytest

ROOT = Path(__file__).resolve().parents[1]


@patch.dict(sys.modules)
def _load_wildcards():
    for name in ("folder_paths", "nodes"):
        sys.modules.setdefault(name, types.ModuleType(name))
    impact = types.ModuleType("impact")
    impact.__path__ = []
    for sub in ("config", "utils"):
        module = types.ModuleType(f"impact.{sub}")
        setattr(impact, sub, module)
        sys.modules[f"impact.{sub}"] = module
    sys.modules["impact"] = impact
    spec = importlib.util.spec_from_file_location("_impact_wildcards_under_test",
                                                  ROOT / "modules" / "impact" / "wildcards.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    impact.config.pack_root = str(ROOT)
    graph_utils = types.ModuleType("comfy_execution.graph_utils")
    graph_utils.is_link = lambda v: (isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)
                                     and isinstance(v[1], (int, float)))
    with patch.dict(sys.modules, {"comfy_execution.graph_utils": graph_utils}):
        spec.loader.exec_module(module)
    impact.wildcards = module
    return impact, module


IMPACT, W = _load_wildcards()

DICTIONARY = {
    "positions": ["sitting sideways on a wooden bench", "standing, arms crossed", "kneeling (one knee) | head up",
                  "lying: on her back", "crouching — café floor"],
    "gestures": ["waving", "pointing at the camera", "sitting sideways on a wooden bench"],
    "scene/outdoor": ["a park at dusk", "a rainy street with __gestures__ strangers"],
    "scene/indoor": ["a library", "2::a kitchen"],
    "outer": ["wearing __clothes__ while __positions__", "plain"],
    "clothes": ["a red coat", "{blue|green} jeans", "__colors__ boots"],
    "colors": ["black", "white"],
    "deep/nested/name": ["deeply nested value"],
    "rngheavy": ["{a|b|c} {d|e} {f|g|h|i}", "x"],
}


@pytest.fixture(autouse=True)
def dictionary():
    W.wildcard_dict.clear()
    W.wildcard_dict.update({k: list(v) for k, v in DICTIONARY.items()})
    W.available_wildcards.clear()
    W.loaded_wildcards.clear()
    W._on_demand_mode = False
    yield


TEMPLATES = [
    "a woman, __positions__, soft light",
    "__positions__ and __positions__ again",
    "sitting sideways on a wooden bench, __gestures__",
    "__outer__, __positions__",
    "__scene/outdoor__ | __scene/indoor__: (__positions__:3@action)",
    "{a|b} __positions__ {c|d|e} __gestures__",
    "__name__ at __nested/name__",
    "2#__colors__ and 3#__positions__",
    "__rngheavy__ then __positions__",
    "# comment line\n__positions__\n# another\nnext __gestures__",
    "{2$$__colors__|x} __positions__",
    "__POSITIONS__ and __Positions__",
    "{__positions__|__gestures__} and __positions__",
    "no wildcards here",
    "__missing_wildcard__ and __positions__",
    "ünïcödé __positions__ ✓, __gestures__",
]


def _check_record(text, record):
    data = json.loads(record)
    assert data["format"] == "wildcard_provenance" and data["version"] == 1
    assert data["text_length"] == len(text)
    assert data["text_sha256"] == W._sha256(text)
    ids = {e["id"] for e in data["expansions"]}
    for e in data["expansions"]:
        assert text[e["start"]:e["end"]] == e["text"]
        if e["parent"] is not None and e["parent"] in ids:
            parent = next(p for p in data["expansions"] if p["id"] == e["parent"])
            assert parent["start"] <= e["start"] and e["end"] <= parent["end"]
    return data


@pytest.mark.parametrize("template", TEMPLATES)
def test_tracking_changes_neither_output_nor_random_draws(template):
    for seed in range(40):
        plain = W.process(template, seed)
        after_plain = random.getstate()
        tracked, record = W.process_with_provenance(template, seed)
        after_tracked = random.getstate()
        assert tracked == plain
        assert after_plain == after_tracked
        _check_record(tracked, record)


def test_simple_expansion_span_and_key():
    text, record = W.process_with_provenance("a woman, __positions__, soft light", 7)
    data = _check_record(text, record)
    (e,) = data["expansions"]
    assert e["token"] == "__positions__" and e["key"] == "positions" and e["parent"] is None
    assert e["text"] in DICTIONARY["positions"]
    assert text == "a woman, " + e["text"] + ", soft light"


def test_repeated_references_are_independent_occurrences():
    seen_distinct = False
    for seed in range(30):
        text, record = W.process_with_provenance("__positions__ and __positions__ again", seed)
        data = _check_record(text, record)
        a, b = sorted(data["expansions"], key=lambda e: e["start"])
        assert a["end"] <= b["start"]
        seen_distinct |= a["text"] != b["text"]
    assert seen_distinct


def test_literal_copy_of_the_expansion_is_not_the_expansion():
    template = "sitting sideways on a wooden bench, __gestures__"
    for seed in range(40):
        text, record = W.process_with_provenance(template, seed)
        (e,) = _check_record(text, record)["expansions"]
        assert e["start"] == len("sitting sideways on a wooden bench, ")


def test_recursive_expansion_records_parent_and_child():
    found = False
    for seed in range(60):
        text, record = W.process_with_provenance("__outer__", seed)
        data = _check_record(text, record)
        outer = [e for e in data["expansions"] if e["key"] == "outer"]
        assert len(outer) == 1 and outer[0]["start"] == 0 and outer[0]["end"] == len(text)
        children = [e for e in data["expansions"] if e["parent"] == outer[0]["id"]]
        if outer[0]["text"] != "plain":
            found = True
            assert {c["key"] for c in children} >= {"positions"}
            for c in children:
                assert c["text"] == text[c["start"]:c["end"]]
    assert found


def test_fallback_records_the_written_reference():
    # __name__ falls back to __*/name__ (any depth); __nested/name__ names no key and has no
    # fallback (it contains '/'), so the engine leaves it unexpanded and nothing is recorded for it.
    text, record = W.process_with_provenance("__name__ at __deep/nested/name__ and __nested/name__", 3)
    data = _check_record(text, record)
    tokens = sorted(e["token"] for e in data["expansions"])
    assert tokens == ["__deep/nested/name__", "__name__"]
    assert all(e["text"] == "deeply nested value" for e in data["expansions"])
    assert next(e for e in data["expansions"] if e["token"] == "__name__")["key"] == "*/name"
    assert text.endswith(" and __nested/name__")


def test_quantifier_expansions():
    text, record = W.process_with_provenance("2#__colors__ and 3#__positions__", 5)
    data = _check_record(text, record)
    # Quantified references become a multi-select option group; their expansions are listed once
    # the option group is resolved around them, or as untraceable.
    assert all(e["key"] in ("colors", "positions") for e in data["expansions"] + data["untraceable"])


def test_option_resolved_around_an_expansion_is_untraceable_not_wrong():
    # A wildcard inside a not-yet-resolved option group is expanded only after the option is
    # selected (options resolve first), so this case records the chosen reference normally.
    for seed in range(20):
        text, record = W.process_with_provenance("{__positions__|__gestures__} and __positions__", seed)
        data = _check_record(text, record)
        assert len(data["expansions"]) == 2


def test_option_multi_select_of_a_wildcard_is_untraceable():
    # {2$$__colors__} selects values of the wildcard inside the option syntax: no single expansion span.
    for seed in range(20):
        text, record = W.process_with_provenance("{2$$__colors__} boots, __positions__", seed)
        data = _check_record(text, record)
        assert [e["key"] for e in data["expansions"]] == ["positions"]
        assert [(u["token"], u["key"]) for u in data["untraceable"]] == [("__colors__", "colors")]
        assert "option syntax" in data["untraceable"][0]["reason"]


def test_comment_lines_shift_spans():
    template = "# comment line\n__positions__\n# another\nnext __gestures__"
    for seed in range(20):
        text, record = W.process_with_provenance(template, seed)
        data = _check_record(text, record)
        assert len(data["expansions"]) == 2


def test_queued_record_is_carried_through_execution():
    template = "a woman, __positions__, soft light"
    populated, queued = W.process_with_provenance(template, 11)
    again, record = W.process_with_provenance(populated, 11, queued=queued)
    assert again == populated
    assert json.loads(record)["expansions"] == json.loads(queued)["expansions"]
    assert json.loads(record)["source_sha256"] == W._sha256(template)


def test_queued_record_of_another_text_is_ignored():
    _, queued = W.process_with_provenance("a woman, __positions__", 1)
    text, record = W.process_with_provenance("a man, standing", 1, queued=queued)
    assert json.loads(record)["expansions"] == []


def test_queued_record_with_comment_lines_in_expansion_is_remapped_or_dropped():
    W.wildcard_dict["commented"] = ["first\n# hidden\nsecond"]
    populated, queued = W.process_with_provenance("x __commented__ y __positions__", 2)
    final, record = W.process_with_provenance(populated, 2, queued=queued)
    assert final == W.process(populated, 2)
    data = _check_record(final, record)
    keys = {e["key"] for e in data["expansions"]}
    assert "positions" in keys


def _compile_defs(path, names, namespace):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    namespace.update(wildcards=W, is_link=W.is_link)
    selected = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])), str(path), "exec"),
         namespace)
    return namespace


def test_queue_handler_and_processor_output_the_same_record():
    feedback = []
    server = types.SimpleNamespace(instance=types.SimpleNamespace(send_sync=lambda *a: feedback.append(a)))
    ns = _compile_defs(ROOT / "modules" / "impact" / "impact_server.py",
                       {"find_input_value", "_constant_text", "onprompt_populate_wildcards"},
                       {"impact": IMPACT, "logging": __import__("logging"), "PromptServer": server})
    processor = _compile_defs(ROOT / "modules" / "impact" / "impact_pack.py", {"ImpactWildcardProcessor"},
                              {"impact": IMPACT})["ImpactWildcardProcessor"]
    template = "portrait, __positions__, __gestures__"
    payload = {"prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {
        "wildcard_text": template, "populated_text": template, "mode": "populate", "seed": 99}}}}
    ns["onprompt_populate_wildcards"](payload)
    inputs = payload["prompt"]["5"]["inputs"]
    assert inputs["populated_text"] == W.process(template, 99)
    assert "wildcard_provenance" in inputs
    text, record = processor().doit(**inputs)
    assert text == inputs["populated_text"]
    data = _check_record(text, record)
    assert [e["key"] for e in sorted(data["expansions"], key=lambda e: e["start"])] == ["positions", "gestures"]
    assert data["source_sha256"] == W._sha256(template)
    # fixed mode with wildcard syntax in populated_text: expanded (and recorded) at execution
    text, record = processor().doit(populated_text=template, seed=4, mode="fixed", wildcard_text="")
    assert text == W.process(template, 4)
    assert len(_check_record(text, record)["expansions"]) == 2
    assert processor.RETURN_TYPES == ("STRING", "WILDCARD_PROVENANCE")
    assert "wildcard_provenance" in processor.INPUT_TYPES()["hidden"]


@pytest.mark.parametrize("corrupt", [
    lambda d: d["expansions"][0].update(start="9"),
    lambda d: d["expansions"][0].update(end=10 ** 6),
    lambda d: d["expansions"][0].update(text="something else"),
    lambda d: d["expansions"][0].pop("key"),
    lambda d: d["expansions"][0].update(id="x"),
    lambda d: d["untraceable"].append({"id": 7, "token": "__a__"}),
    lambda d: d.update(text_length=None),
    lambda d: d.update(expansions="not a list"),
])
def test_malformed_stored_record_is_dropped_not_raised(corrupt):
    template = "a woman, __positions__"
    populated, queued = W.process_with_provenance(template, 3)
    data = json.loads(queued)
    corrupt(data)
    tracker = W.WildcardProvenance()
    assert tracker.seed(json.dumps(data), populated) is False
    assert tracker.records == []
    text, record = W.process_with_provenance(populated, 3, queued=json.dumps(data))
    assert text == populated and json.loads(record)["expansions"] == []


def test_stored_record_is_dropped_when_populated_text_is_edited():
    populated, queued = W.process_with_provenance("a woman, __positions__", 3)
    edited = populated.replace("a woman", "a man")
    text, record = W.process_with_provenance(edited, 3, queued=queued)
    assert text == edited and json.loads(record)["expansions"] == []
    # The unedited text replays the stored record exactly.
    text, record = W.process_with_provenance(populated, 3, queued=queued)
    assert json.loads(record)["expansions"] == json.loads(queued)["expansions"]


def test_queue_handler_stores_the_record_for_replay():
    feedback = []
    server = types.SimpleNamespace(instance=types.SimpleNamespace(send_sync=lambda *a: feedback.append(a)))
    ns = _compile_defs(ROOT / "modules" / "impact" / "impact_server.py",
                       {"find_input_value", "_constant_text", "onprompt_populate_wildcards"},
                       {"impact": IMPACT, "logging": __import__("logging"), "PromptServer": server})
    processor = _compile_defs(ROOT / "modules" / "impact" / "impact_pack.py", {"ImpactWildcardProcessor"},
                              {"impact": IMPACT})["ImpactWildcardProcessor"]
    template = "portrait, __positions__"
    workflow = {"nodes": [{"id": 5, "type": "ImpactWildcardProcessor", "properties": {},
                           "widgets_values": [template, "", "populate", 21, "fixed", "Select"]},
                          {"id": 6, "type": "Other", "widgets_values": ["x"]}]}
    payload = {"client_id": "client-a", "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {
        "wildcard_text": template, "populated_text": "", "mode": "populate", "seed": 21,
        "wildcard_feedback_id": "a" * 32}}},
        "extra_data": {"extra_pnginfo": {"workflow": workflow}}}
    ns["onprompt_populate_wildcards"](payload)
    inputs = payload["prompt"]["5"]["inputs"]
    record = inputs["wildcard_provenance"]
    assert "wildcard_feedback_id" not in inputs
    assert feedback == [("impact-wildcard-feedback", {
        "node_id": "5", "feedback_id": "a" * 32, "mode": "populate",
        "wildcard_provenance": record, "populated_text": inputs["populated_text"]}, "client-a")]
    saved = workflow["nodes"][0]
    assert saved["properties"]["wildcard_provenance"] == record
    assert saved["widgets_values"][1:3] == [inputs["populated_text"], "reproduce"]
    assert "properties" not in workflow["nodes"][1]
    # Replay of the saved node: reproduce mode is not populated again and submits the stored record.
    feedback.clear()
    replay = {"client_id": "client-b", "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {
        "wildcard_text": template, "populated_text": saved["widgets_values"][1], "mode": "reproduce",
        "seed": 22, "wildcard_provenance": saved["properties"]["wildcard_provenance"],
        "wildcard_feedback_id": "b" * 32}}}}
    ns["onprompt_populate_wildcards"](replay)
    replay_inputs = replay["prompt"]["5"]["inputs"]
    assert replay_inputs["wildcard_provenance"] == record
    assert "wildcard_feedback_id" not in replay_inputs
    assert feedback == [("impact-wildcard-feedback", {
        "node_id": "5", "feedback_id": "b" * 32, "mode": "populate"}, "client-b")]
    text, out = processor().doit(**replay_inputs)
    assert text == inputs["populated_text"]
    assert json.loads(out)["expansions"] == json.loads(record)["expansions"]


@pytest.mark.parametrize("client,receipt", [(None, "a" * 32), ("client-a", None), ("client-a", "bad")])
def test_unowned_feedback_is_not_broadcast(client, receipt):
    feedback = []
    server = types.SimpleNamespace(instance=types.SimpleNamespace(send_sync=lambda *a: feedback.append(a)))
    ns = _compile_defs(ROOT / "modules" / "impact" / "impact_server.py",
                       {"find_input_value", "_constant_text", "onprompt_populate_wildcards"},
                       {"impact": IMPACT, "logging": __import__("logging"), "PromptServer": server})
    payload = {"client_id": client, "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {
        "wildcard_text": "__positions__", "populated_text": "", "mode": "populate", "seed": 21,
        "wildcard_feedback_id": receipt}}}}
    ns["onprompt_populate_wildcards"](payload)
    inputs = payload["prompt"]["5"]["inputs"]
    assert not feedback
    assert "wildcard_feedback_id" not in inputs
    _check_record(inputs["populated_text"], inputs["wildcard_provenance"])


def test_population_feedback_is_client_scoped_for_overlapping_node_ids():
    feedback = []
    server = types.SimpleNamespace(instance=types.SimpleNamespace(send_sync=lambda *a: feedback.append(a)))
    ns = _compile_defs(ROOT / "modules" / "impact" / "impact_server.py",
                       {"find_input_value", "_constant_text", "onprompt_populate_wildcards"},
                       {"impact": IMPACT, "logging": __import__("logging"), "PromptServer": server})
    for client, template, token in (("client-a", "portrait, __positions__", "a" * 32),
                                    ("client-b", "landscape, __colors__", "b" * 32)):
        payload = {"client_id": client, "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {
            "wildcard_text": template, "populated_text": "", "mode": "populate", "seed": 21,
            "wildcard_feedback_id": token}}}}
        ns["onprompt_populate_wildcards"](payload)
        inputs = payload["prompt"]["5"]["inputs"]
        assert feedback[-1] == ("impact-wildcard-feedback", {
            "node_id": "5", "feedback_id": token, "mode": "populate",
            "populated_text": inputs["populated_text"], "wildcard_provenance": inputs["wildcard_provenance"]}, client)
        assert "wildcard_feedback_id" not in inputs
    assert len(feedback) == 2
    assert feedback[0][1]["populated_text"] != feedback[1][1]["populated_text"]
