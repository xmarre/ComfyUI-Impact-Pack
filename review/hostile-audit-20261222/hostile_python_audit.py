"""Independent hostile Python audit for meta PR #8 and Impact-Pack PR #26 (+ PR #25)."""
import ast
import hashlib
import importlib
import json
import logging
import sys
import tempfile
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
from PIL import Image


def load_meta_node(repo_dir: Path, pkg_name: str):
    orig = dict(sys.modules)
    try:
        fp = ModuleType("folder_paths")
        tmp_out = tempfile.mkdtemp(prefix=f"{pkg_name}_")
        fp.get_output_directory = lambda: tmp_out
        def _save_path(prefix, output, *_):
            p = Path(output) / prefix
            return (str(p.parent), p.name, 1, "", p.name)
        fp.get_save_image_path = _save_path
        sys.modules["folder_paths"] = fp

        pkg = ModuleType(pkg_name)
        pkg.__path__ = [str(repo_dir / "modules")]
        sys.modules[pkg_name] = pkg
        for sub in ("hook", "capture", "trace"):
            m = ModuleType(f"{pkg_name}.{sub}")
            m.Capture = SimpleNamespace(gen_parameters_str=lambda d: "Steps: 20\n" if d else "")
            m.Trace = SimpleNamespace()
            sys.modules[f"{pkg_name}.{sub}"] = m
            setattr(pkg, sub, m)
        mod = importlib.import_module(f"{pkg_name}.nodes.node")
        return mod.SaveImageWithMetaData, Path(tmp_out)
    finally:
        for k in list(sys.modules):
            if k not in orig:
                sys.modules.pop(k, None)


def audit_meta(label: str, repo_dir: Path):
    cls, out = load_meta_node(repo_dir, f"_audit_meta_{label}")
    results = {}
    img = np.zeros((1, 8, 8, 3), dtype=np.float32)

    # 1. Clean jpg_with_json, webp_with_json, png_with_json
    for fmt in ("jpg_with_json", "webp_with_json", "png_with_json"):
        wf = {
            "id": "g-1", "last_node_id": 70, "last_link_id": 1,
            "nodes": [{"id": 70, "type": "SaveImageWithMetaData"}],
            "links": [], "extensions": {"seed_widgets": {"1": 0}}, "version": 0.4,
        }
        wf_before = json.loads(json.dumps(wf))
        sub_out = out / fmt
        cls().save_images(
            img, filename_prefix=f"{fmt}_img", subdirectory_name=fmt,
            extra_pnginfo={"workflow": wf}, output_format=fmt, metadata_scope="workflow_only",
        )
        (sidecar,) = sorted(sub_out.glob("*.json"))
        sc_data = json.loads(sidecar.read_text(encoding="utf-8"))
        entry = {
            "sidecar_has_top_workflow": "workflow" in sc_data,
            "sidecar_eq_input": sc_data == wf_before,
            "input_mutated": wf != wf_before,
            "sidecar_bytes": sidecar.stat().st_size,
        }
        if fmt == "png_with_json":
            (png_file,) = sorted(sub_out.glob("*.png"))
            with Image.open(png_file) as im:
                png_wf = json.loads(im.info["workflow"])
                entry["png_has_top_workflow"] = "workflow" in png_wf
                entry["png_eq_input"] = png_wf == wf_before
        results[fmt] = entry

    # 2. Pre-contaminated workflow (depth 2) — does node.py strip it in PNG or sidecar?
    inner = {"id": "g-2", "last_node_id": 1, "last_link_id": 0, "nodes": [], "links": [], "version": 0.4}
    contam = {
        "id": "g-2", "last_node_id": 2, "last_link_id": 0,
        "nodes": [{"id": 2}], "links": [],
        "extensions": {"workflow": {"id": "g-2", "last_node_id": 1, "last_link_id": 0, "nodes": [], "links": [], "extensions": {"workflow": inner}, "version": 0.4}},
        "version": 0.4,
    }
    cls().save_images(
        img, filename_prefix="contam", subdirectory_name="contam",
        extra_pnginfo={"workflow": contam}, output_format="png_with_json", metadata_scope="workflow_only",
    )
    (sc_c,) = sorted((out / "contam").glob("*.json"))
    (png_c,) = sorted((out / "contam").glob("*.png"))
    sc_c_data = json.loads(sc_c.read_text(encoding="utf-8"))
    with Image.open(png_c) as im:
        png_c_data = json.loads(im.info["workflow"])
    results["pre_contaminated_input"] = {
        "sidecar_keeps_ext_workflow": "workflow" in sc_c_data.get("extensions", {}),
        "sidecar_has_top_workflow": "workflow" in sc_c_data,
        "png_keeps_ext_workflow": "workflow" in png_c_data.get("extensions", {}),
    }

    # 3. Pre-existing non-wrapper top-level workflow key in extra_pnginfo
    legit_top = {
        "id": "g-3", "last_node_id": 1, "last_link_id": 0, "nodes": [], "links": [], "version": 0.4,
        "workflow": {"owner": "custom", "version": "note"},
    }
    cls().save_images(
        img, filename_prefix="legit", subdirectory_name="legit",
        extra_pnginfo={"workflow": legit_top}, output_format="jpg_with_json", metadata_scope="workflow_only",
    )
    (sc_l,) = sorted((out / "legit").glob("*.json"))
    results["legit_top_workflow_preserved"] = json.loads(sc_l.read_text(encoding="utf-8")).get("workflow") == {"owner": "custom", "version": "note"}

    print(json.dumps({"meta": label, "results": results}))


def load_impact_server(repo_dir: Path, expand_fn):
    server_path = repo_dir / "modules" / "impact" / "impact_server.py"
    names = {"find_input_value", "resolve_wildcard_text_input", "onprompt_populate_wildcards", "onprompt"}
    tree = ast.parse(server_path.read_text(encoding="utf-8"))
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    sent = []
    ns = {
        "impact": SimpleNamespace(wildcards=SimpleNamespace(
            process=expand_fn,
            process_with_provenance=lambda text, seed, queued=None: (expand_fn(text, seed), json.dumps({
                "format": "wildcard_provenance", "version": 1,
                "text_sha256": hashlib.sha256(expand_fn(text, seed).encode()).hexdigest(),
                "text_length": len(expand_fn(text, seed)),
                "expansions": [{"id": 0, "parent": None, "token": "__pos__", "start": 0, "end": len(expand_fn(text, seed)), "text": expand_fn(text, seed)}],
                "untraceable": [],
            })),
        )),
        "logging": logging,
        "PromptServer": SimpleNamespace(instance=SimpleNamespace(
            send_sync=lambda *args: sent.append(args)
        )),
        "onprompt_for_remote": lambda _: None,
        "onprompt_for_switch": lambda _: None,
        "onprompt_for_pickers": lambda _: None,
        "gc_preview_bridge_cache": lambda _: None,
        "workflow_imagereceiver_update": lambda _: None,
        "regional_sampler_seed_update": lambda _: None,
        "core": SimpleNamespace(current_prompt=None),
    }
    exec(compile(tree, str(server_path), "exec"), ns)
    return ns["onprompt_populate_wildcards"], ns["onprompt"], sent


def audit_impact(label: str, repo_dir: Path):
    def expand(text, seed, *_):
        return text.replace("__pos__", f"standing_{seed}")

    populate, onprompt, sent = load_impact_server(repo_dir, expand)
    results = {}

    # 1. Normal populate (Processor & Encode)
    for ntype in ("ImpactWildcardProcessor", "ImpactWildcardEncode"):
        node = {
            "id": 5, "type": ntype, "properties": {},
            "widgets_values": ["__pos__", "old", "populate", 21],
            "widgets_values_named": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21},
        }
        payload = {
            "client_id": "c1",
            "prompt": {"5": {"class_type": ntype, "inputs": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21}}},
            "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node]}}},
        }
        populate(payload)
        results[f"normal_{ntype}"] = {
            "pos": node["widgets_values"][1:3],
            "named": [node["widgets_values_named"]["populated_text"], node["widgets_values_named"]["mode"]],
            "prompt_inputs": [payload["prompt"]["5"]["inputs"]["populated_text"], payload["prompt"]["5"]["inputs"]["mode"]],
            "has_provenance_prop": "wildcard_provenance" in node.get("properties", {}),
        }

    # 2. Short widgets_values with widgets_values_named present (half-mutation test!)
    for bad_wv_name, bad_wv in [("empty", []), ("len2", ["__pos__", "old"]), ("dict", {"populated_text": "old", "mode": "populate"})]:
        node = {
            "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
            "widgets_values": bad_wv,
            "widgets_values_named": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21},
        }
        payload = {
            "client_id": "c1",
            "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21}}},
            "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node]}}},
        }
        raised = None
        try:
            populate(payload)
        except Exception as e:
            raised = type(e).__name__
        results[f"bad_wv_{bad_wv_name}"] = {
            "raised": raised,
            "named_after": [node["widgets_values_named"]["populated_text"], node["widgets_values_named"]["mode"]],
            "wv_after": node["widgets_values"],
        }

    # 3. Missing widgets_values, only widgets_values_named
    node = {
        "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
        "widgets_values_named": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21},
    }
    populate({
        "client_id": "c1",
        "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21}}},
        "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node]}}},
    })
    results["only_named_no_pos"] = [node["widgets_values_named"]["populated_text"], node["widgets_values_named"]["mode"]]

    # 4. Non-dict widgets_values_named (None)
    node = {
        "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
        "widgets_values": ["__pos__", "old", "populate", 21],
        "widgets_values_named": None,
    }
    populate({
        "client_id": "c1",
        "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21}}},
        "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node]}}},
    })
    results["named_none"] = {"pos": node["widgets_values"][1:3], "named": node["widgets_values_named"]}

    # 5. Subgraph node ("10:5") vs root node (5)
    root_node = {
        "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
        "widgets_values": ["__pos__", "root_old", "populate", 1],
        "widgets_values_named": {"wildcard_text": "__pos__", "populated_text": "root_old", "mode": "populate", "seed": 1},
    }
    sg_node = {
        "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
        "widgets_values": ["__pos__", "sg_old", "populate", 2],
        "widgets_values_named": {"wildcard_text": "__pos__", "populated_text": "sg_old", "mode": "populate", "seed": 2},
    }
    sg_payload = {
        "client_id": "c1",
        "prompt": {"10:5": {"class_type": "ImpactWildcardProcessor", "inputs": {"wildcard_text": "__pos__", "populated_text": "sg_old", "mode": "populate", "seed": 2}}},
        "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [root_node], "definitions": {"subgraphs": [{"id": "sg", "nodes": [sg_node]}]}}}},
    }
    populate(sg_payload)
    results["subgraph_10_5_vs_root_5"] = {
        "root_touched": root_node["widgets_values"][1] != "root_old",
        "sg_workflow_updated": sg_node["widgets_values"][1] != "sg_old",
        "sg_prompt_updated": sg_payload["prompt"]["10:5"]["inputs"]["populated_text"],
    }

    # 6. Legacy bool mode=True
    node = {
        "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
        "widgets_values": ["__pos__", "old", True, 21],
        "widgets_values_named": {"wildcard_text": "__pos__", "populated_text": "old", "mode": True, "seed": 21},
    }
    populate({
        "client_id": "c1",
        "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {"wildcard_text": "__pos__", "populated_text": "old", "mode": True, "seed": 21}}},
        "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node]}}},
    })
    results["legacy_bool_mode"] = {
        "pos": node["widgets_values"][1:3],
        "named": [node["widgets_values_named"]["populated_text"], node["widgets_values_named"]["mode"]],
    }

    # 7. Wildcard text changed / reproduce replay check
    def expand_v2(text, seed, *_):
        return text.replace("__pos__", f"sitting_{seed}")

    populate_v2, _, _ = load_impact_server(repo_dir, expand_v2)
    node_saved = {
        "id": 5, "type": "ImpactWildcardProcessor", "properties": {},
        "widgets_values": ["__pos__", "old", "populate", 21],
        "widgets_values_named": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21},
    }
    populate({
        "client_id": "c1",
        "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {"wildcard_text": "__pos__", "populated_text": "old", "mode": "populate", "seed": 21}}},
        "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node_saved]}}},
    })
    # Simulate ComfyUI v1.63.0 restoring from widgets_values_named, then queueing against v2 wildcards
    restored = node_saved["widgets_values_named"]
    replay_payload = {
        "client_id": "c1",
        "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {
            "wildcard_text": restored["wildcard_text"],
            "populated_text": restored["populated_text"],
            "mode": restored["mode"],
            "seed": restored["seed"],
        }}},
        "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node_saved]}}},
    }
    populate_v2(replay_payload)
    prov_match = None
    if "wildcard_provenance" in node_saved.get("properties", {}):
        prov = json.loads(node_saved["properties"]["wildcard_provenance"])
        prov_match = prov["text_sha256"] == hashlib.sha256(replay_payload["prompt"]["5"]["inputs"]["populated_text"].encode()).hexdigest()
    results["replay_after_wildcard_change"] = {
        "replayed_text": replay_payload["prompt"]["5"]["inputs"]["populated_text"],
        "expected": "standing_21",
        "reproduced_exact": replay_payload["prompt"]["5"]["inputs"]["populated_text"] == "standing_21",
        "provenance_matches_replayed": prov_match,
    }

    print(json.dumps({"impact": label, "results": results}))


if __name__ == "__main__":
    base = Path("/home/antigravity/review_work")
    audit_meta("base", base / "meta_base")
    audit_meta("pr8", base / "meta_pr8")
    audit_impact("base", base / "impact_base")
    audit_impact("pr26", base / "impact_pr26")
    audit_impact("pr25", base / "impact_pr25")
    audit_impact("merged", base / "impact_merged")
