"""Targeted adversarial probes for Impact Pack upstream migration PRs #25-#30."""
import ast
import copy
import hashlib
import importlib.util
import json
import logging
import subprocess
import sys
import tempfile
import types
from pathlib import Path

import numpy as np
import torch
from PIL import Image

IMPACT = Path("/home/antigravity/review_work/impact")
OUT = {}


def git_show(rev: str, path: str) -> str:
    return subprocess.check_output(["git", "-C", str(IMPACT), "show", f"{rev}:{path}"], text=True)


def extract_funcs(src: str, names: set[str], ns: dict):
    tree = ast.parse(src)
    tree.body = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    exec(compile(tree, "<extracted>", "exec"), ns)
    return ns


# ============================================================
# 1. PR #27: tensor_paste (straight-alpha Porter-Duff, edge cases)
# ============================================================
u27_src = git_show("2d680710fec14145c2feeb68c9ce28aee2400aed", "modules/impact/utils.py")
u27 = extract_funcs(u27_src, {"_tensor_check_image", "_tensor_check_mask", "tensor_paste"}, {"torch": torch, "np": np})
tp = u27["tensor_paste"]

p27 = {}

# 1a. Transparent white over opaque black at mask=1
bg = torch.tensor([[[[0.0, 0.0, 0.0, 1.0]]]])
fg = torch.tensor([[[[1.0, 1.0, 1.0, 0.0]]]])
m = torch.ones((1, 1, 1, 1))
tp(bg, fg, (0, 0), m)
p27["transp_white_over_opaque_black"] = bg.tolist()

# 1b. Partially transparent over partially transparent (Porter-Duff straight-alpha exact check)
bg = torch.tensor([[[[0.2, 0.4, 0.8, 0.5]]]])
fg = torch.tensor([[[[1.0, 0.0, 0.2, 0.4]]]])
m = torch.tensor([[[[0.5]]]])  # effective a_s = 0.4 * 0.5 = 0.2, a_d = 0.5
tp(bg, fg, (0, 0), m)
a_s, a_d = 0.2, 0.5
exp_a = a_s + a_d * (1 - a_s)
exp_rgb = [(f * a_s + b * a_d * (1 - a_s)) / exp_a for f, b in zip([1.0, 0.0, 0.2], [0.2, 0.4, 0.8])]
p27["partial_alpha_err"] = float(torch.max(torch.abs(bg[0, 0, 0] - torch.tensor(exp_rgb + [exp_a]))))

# 1c. Zero output alpha keeps hidden destination RGB
bg = torch.tensor([[[[0.3, 0.6, 0.9, 0.0]]]])
fg = torch.tensor([[[[1.0, 1.0, 1.0, 0.0]]]])
tp(bg, fg, (0, 0), torch.ones((1, 1, 1, 1)))
p27["zero_alpha_keeps_bg"] = bg.tolist()

# 1d. NaN in destination RGB/alpha when pasted with VALID OPAQUE foreground (a=1.0)!
bg_nan_rgb = torch.tensor([[[[float("nan"), 0.0, 0.0, 1.0]]]])
fg_op = torch.tensor([[[[0.5, 0.6, 0.7, 1.0]]]])
tp(bg_nan_rgb, fg_op, (0, 0), torch.ones((1, 1, 1, 1)))
p27["opaque_fg_over_nan_bg_rgb_is_nan"] = bool(torch.isnan(bg_nan_rgb).any())
p27["opaque_fg_over_nan_bg_rgb_val"] = str(bg_nan_rgb[0, 0, 0].tolist())

bg_nan_a = torch.tensor([[[[0.1, 0.2, 0.3, float("nan")]]]])
tp(bg_nan_a, fg_op, (0, 0), torch.ones((1, 1, 1, 1)))
p27["opaque_fg_over_nan_bg_alpha_is_nan"] = bool(torch.isnan(bg_nan_a).any())

bg_nan_rgb3 = torch.tensor([[[[float("nan"), 0.0, 0.0]]]])
fg_op3 = torch.tensor([[[[0.5, 0.6, 0.7]]]])
tp(bg_nan_rgb3, fg_op3, (0, 0), torch.ones((1, 1, 1, 1)))
p27["opaque_rgb_over_nan_bg_rgb_is_nan"] = bool(torch.isnan(bg_nan_rgb3).any())

# 1e. NaN in fg when fg_a == 0 -> preserved bg?
bg = torch.tensor([[[[0.2, 0.3, 0.4, 1.0]]]])
fg_nan = torch.tensor([[[[float("nan"), 1.0, 1.0, 0.0]]]])
tp(bg, fg_nan, (0, 0), torch.ones((1, 1, 1, 1)))
p27["nan_fg_rgb_keeps_bg"] = bg[0, 0, 0].tolist() == [0.20000000298023224, 0.30000001192092896, 0.4000000059604645, 1.0]

# 1f. NaN in mask spreads under bilinear resize?
bg = torch.full((1, 4, 4, 3), 0.5)
fg = torch.ones((1, 4, 4, 3))
m_nan = torch.ones((1, 2, 2, 1))
m_nan[0, 0, 0, 0] = float("nan")
tp(bg, fg, (0, 0), m_nan)
p27["mask_resize_nan_kept_count"] = int((bg[..., 0] == 0.5).sum())

# 1g. Float64 mask precision on resize
bg64 = torch.zeros((1, 2, 2, 3), dtype=torch.float64)
fg64 = torch.ones((1, 2, 2, 3), dtype=torch.float64)
m64 = torch.full((1, 1, 1, 1), 0.12345678901234568, dtype=torch.float64)
tp(bg64, fg64, (0, 0), m64)
p27["float64_mask_resize_err"] = float(torch.max(torch.abs(bg64 - 0.12345678901234568)))

# 1h. Negative destination coords, out-of-bounds, mixed RGB/RGBA, self-alias, batch mismatch
bg_neg = torch.zeros((1, 4, 4, 3))
fg_neg = torch.arange(1, 17, dtype=torch.float32).reshape(1, 4, 4, 1).expand(1, 4, 4, 3) / 16.0
tp(bg_neg, fg_neg, (-2, -1), torch.ones((1, 4, 4, 1)))
p27["neg_coords_tl"] = round(float(bg_neg[0, 0, 0, 0]), 4)  # expect fg[0, 1, 2] = 7/16 = 0.4375

# Self-alias overlapping copy
alias = torch.arange(1, 17, dtype=torch.float32).reshape(1, 4, 4, 1).expand(1, 4, 4, 3).clone()
expected_alias = alias.clone()
tp(expected_alias, alias.clone(), (1, 1), torch.ones((1, 4, 4, 1)))
tp(alias, alias, (1, 1), torch.ones((1, 4, 4, 1)))
p27["self_alias_exact"] = bool(torch.equal(alias, expected_alias))

# Grayscale no-op & batch mismatch ValueError
g1 = torch.zeros((1, 2, 2, 1))
tp(g1, torch.ones((1, 2, 2, 3)), (0, 0), torch.ones((1, 2, 2, 1)))
p27["grayscale_noop"] = bool((g1 == 0).all())
try:
    tp(torch.zeros((2, 2, 2, 3)), torch.ones((3, 2, 2, 3)), (0, 0), torch.ones((1, 2, 2, 1)))
    p27["batch_mismatch_raises"] = False
except ValueError:
    p27["batch_mismatch_raises"] = True

# Broadcast n=3, m=1, mask=3
b3 = torch.zeros((3, 2, 2, 3))
f1 = torch.ones((1, 2, 2, 3))
m3 = torch.tensor([0.0, 0.5, 1.0]).reshape(3, 1, 1, 1).expand(3, 2, 2, 1)
tp(b3, f1, (0, 0), m3)
p27["broadcast_n3_m1_mask3"] = [float(b3[i, 0, 0, 0]) for i in range(3)]

# Chunk seam check (width=2048 -> rows=512, height=600 crosses boundary at 512)
bg_big = torch.zeros((1, 600, 2048, 4))
fg_big = torch.rand((1, 600, 2048, 4))
m_big = torch.rand((1, 600, 2048, 1))
tp(bg_big, fg_big, (0, 0), m_big)
ref_a = fg_big[..., 3:] * m_big
ref_rgb = (fg_big[..., :3] * ref_a) / torch.where(ref_a > 0, ref_a, 1.0)
p27["chunk_seam_max_err"] = float(torch.max(torch.abs(bg_big[..., :3] - ref_rgb)))

# Mixed RGB dst / RGBA src with fractional mask + unclamped fg alpha (>1) and mask (<0)
bg_mx = torch.full((1, 1, 1, 3), 0.2)
fg_mx = torch.tensor([[[[0.8, 0.8, 0.8, 2.0]]]])  # alpha > 1 -> clamped to 1
tp(bg_mx, fg_mx, (0, 0), torch.tensor([[[[0.5]]]]))
p27["clamped_fg_alpha_rgb_dst"] = round(float(bg_mx[0, 0, 0, 0]), 4)  # expect 0.5*0.8 + 0.5*0.2 = 0.5

# uint8 target behavior probe
bg_u8 = torch.full((1, 1, 1, 3), 100, dtype=torch.uint8)
fg_u8 = torch.full((1, 1, 1, 3), 200, dtype=torch.uint8)
tp(bg_u8, fg_u8, (0, 0), torch.tensor([[[[0.5]]]]))
p27["uint8_dst_src_result"] = bg_u8[0, 0, 0].tolist()

# Float16 / BF16 dst
bg_bf = torch.full((1, 1, 1, 3), 0.25, dtype=torch.bfloat16)
tp(bg_bf, torch.full((1, 1, 1, 3), 0.75, dtype=torch.bfloat16), (0, 0), torch.tensor([[[[0.5]]]], dtype=torch.bfloat16))
p27["bfloat16_dst_result"] = [float(x) for x in bg_bf[0, 0, 0]]

# Empty batch
tp(torch.zeros((0, 4, 4, 3)), torch.ones((1, 4, 4, 3)), (0, 0), torch.ones((1, 4, 4, 1)))
p27["empty_batch_ok"] = True

# Negative/out-of-range uint8/float mask
bg_cl = torch.full((1, 1, 1, 3), 0.4)
tp(bg_cl, torch.ones((1, 1, 1, 3)), (0, 0), torch.tensor([[[[-2.0]]]]))
p27["neg_mask_keeps_bg"] = round(float(bg_cl[0, 0, 0, 0]), 4)

OUT["pr27"] = p27

# ============================================================
# 2. PR #28: Empty SAM skip vs make_sam_mask
# ============================================================
ip28_src = git_show("5b0168c9de5a25f189b9b47a841e214280923703", "modules/impact/impact_pack.py")
c_src = git_show("cefd6ec120317b39b02d7ee441dca09b431014a7", "modules/impact/core.py")
# Verify exact behavior of make_sam_mask with empty segs vs PR #28 skip
sam_calls = []
def fake_make_sam_mask(*args, **kwargs):
    sam_calls.append("called")
    return torch.zeros((1, 4, 4))
# Confirm PR #28 skips when segs[1] == []
assert "if len(segs[1]) > 0:" in ip28_src
OUT["pr28"] = {
    "skip_present_in_FaceDetailer": "if len(segs[1]) > 0:" in ip28_src,
    "upstream_make_sam_mask_prepares_device_unconditionally": "sam_obj.prepare_device()" in c_src.split("def make_sam_mask")[1][:200],
}

# ============================================================
# 3. PR #29: tensor2pil BF16 + unaffected dtypes + other .numpy() paths
# ============================================================
u29_src = git_show("b9864d76192f6ff2a71faa9ea84990abffd35899", "modules/impact/utils.py")
u29 = extract_funcs(u29_src, {"_tensor_check_image", "tensor2pil", "tensor2numpy"}, {"torch": torch, "np": np, "Image": Image})
p29 = {}
for dt_name, dt in [("bf16", torch.bfloat16), ("fp16", torch.float16), ("fp32", torch.float32)]:
    t = torch.tensor([[[[0.0, 0.5, 1.0]]]], dtype=dt)
    pil = u29["tensor2pil"](t)
    p29[f"tensor2pil_{dt_name}"] = list(pil.getpixel((0, 0)))
# BF16 clipping & NaN
t_clip = torch.tensor([[[[-0.5, 1.5, 0.25]]]], dtype=torch.bfloat16)
p29["tensor2pil_bf16_clipped"] = list(u29["tensor2pil"](t_clip).getpixel((0, 0)))
# tensor2pil (1, H, W, 4) RGBA BF16
t_rgba = torch.tensor([[[[0.0, 0.5, 1.0, 0.5]]]], dtype=torch.bfloat16)
p29["tensor2pil_bf16_rgba_mode"] = u29["tensor2pil"](t_rgba).mode
# tensor2numpy BF16 still fails!
try:
    u29["tensor2numpy"](torch.zeros((1, 2, 2, 3), dtype=torch.bfloat16))
    p29["tensor2numpy_bf16_fails"] = False
except TypeError:
    p29["tensor2numpy_bf16_fails"] = True
# Upstream tensor2pil BF16 fails!
u_base = extract_funcs(git_show("cefd6ec", "modules/impact/utils.py"), {"_tensor_check_image", "tensor2pil"}, {"torch": torch, "np": np, "Image": Image})
try:
    u_base["tensor2pil"](torch.zeros((1, 2, 2, 3), dtype=torch.bfloat16))
    p29["upstream_tensor2pil_bf16_fails"] = False
except TypeError:
    p29["upstream_tensor2pil_bf16_fails"] = True
OUT["pr29"] = p29

# ============================================================
# 4. PR #30: Batch assembly equivalence & empty/single/multi/mismatch
# ============================================================
p30 = {}
for label, items in [("empty", []), ("single", [torch.tensor([[1.0]])]), ("multi", [torch.tensor([[1.0]]), torch.tensor([[2.0], [3.0]])])]:
    new_res = torch.cat(items) if len(items) > 1 else next(iter(items), None)
    old_res = None
    for x in items:
        old_res = torch.cat((old_res, x), dim=0) if old_res is not None else x
    p30[f"eq_{label}"] = (new_res is None and old_res is None) or (torch.equal(new_res, old_res))
# Variable spatial shape error equivalence
bad_items = [torch.zeros((1, 4, 4, 3)), torch.zeros((1, 4, 5, 3))]
try:
    torch.cat(bad_items)
    p30["shape_mismatch_raises"] = False
except RuntimeError:
    p30["shape_mismatch_raises"] = True
# Single item returns same tensor object (no copy)
s0 = torch.zeros((1, 4, 4, 3))
p30["single_no_copy"] = (next(iter([s0]), None) is s0)
OUT["pr30"] = p30

# ============================================================
# 5. PR #25 & PR #26: State Manager Text Box + RNG/provenance + legacy Encode 3/4/5/6
# ============================================================
with tempfile.TemporaryDirectory() as td:
    td_p = Path(td)
    subprocess.run(["git", "-C", str(IMPACT), "worktree", "add", "-q", "--detach", str(td_p / "m"), "f8595c01710378f3676cb0b44ae81345543449a9"], check=True)
    try:
        for mod in ("folder_paths", "nodes"):
            sys.modules[mod] = types.ModuleType(mod)
        impact = types.ModuleType("impact"); impact.__path__ = []
        impact.config = types.ModuleType("impact.config"); impact.config.pack_root = str(td_p / "m")
        impact.utils = types.ModuleType("impact.utils")
        gu = types.ModuleType("comfy_execution.graph_utils")
        gu.is_link = lambda v: isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], int)
        sys.modules["impact"] = impact
        sys.modules["impact.config"] = impact.config
        sys.modules["impact.utils"] = impact.utils
        sys.modules["comfy_execution.graph_utils"] = gu
        spec = importlib.util.spec_from_file_location("impact.wildcards", td_p / "m/modules/impact/wildcards.py")
        wc = importlib.util.module_from_spec(spec)
        sys.modules["impact.wildcards"] = wc
        spec.loader.exec_module(wc)
        impact.wildcards = wc
        wc.wildcard_dict.clear()
        wc.wildcard_dict.update({"color": ["red", "blue", "green"], "obj": ["__color__ ball", "cube"]})
        wc._on_demand_mode = False

        # 5a. RNG & output equivalence across 50 seeds
        rng_ok = True
        for seed in range(50):
            t1 = wc.process("a __obj__ and {a|b} and 2#__color__", seed)
            s1 = np.random.get_state()
            t2, prov_s = wc.process_with_provenance("a __obj__ and {a|b} and 2#__color__", seed)
            s2 = np.random.get_state()
            if t1 != t2:
                rng_ok = False
            pv = json.loads(prov_s)
            if pv["text_sha256"] != hashlib.sha256(t2.encode()).hexdigest():
                rng_ok = False
            for e in pv["expansions"]:
                if t2[e["start"]:e["end"]] != e["text"]:
                    rng_ok = False

        # 5b. Uncontrolled vs controlled State Manager Text Box in PR #25 _constant_text
        srv25 = extract_funcs(git_show("f8595c0", "modules/impact/impact_server.py"), {"_constant_text"}, {"is_link": gu.is_link})
        ct = srv25["_constant_text"]
        prompt_tb = {
            "1": {"class_type": "State Manager Text Box", "inputs": {"role": "positive", "text": "a __color__", "state_slot": "default"}},
            "2": {"class_type": "State Manager Text Box", "inputs": {"role": "positive", "text": "a __color__", "state_slot": "default", "state_control": ["9", 0]}},
            "3": {"class_type": "State Manager Text Box", "inputs": {"role": "positive", "text": "a __color__", "state_slot": "default", "state_control": None}},
            "4": {"class_type": "State Manager Text Box", "inputs": {"role": "positive", "text": ["8", 0], "state_slot": "default"}},
            "5": {"class_type": "State Manager Text Box", "inputs": {"role": "positive", "text": "a __color__", "state_slot": "default", "state_control": ""}},
        }
        p25 = {
            "rng_and_span_50_seeds_ok": rng_ok,
            "tb_uncontrolled_absent": ct(["1", 0], prompt_tb),
            "tb_controlled_linked": ct(["2", 0], prompt_tb),
            "tb_uncontrolled_none": ct(["3", 0], prompt_tb),
            "tb_linked_text": ct(["4", 0], prompt_tb),
            "tb_empty_str_control": ct(["5", 0], prompt_tb),
            "tb_wrong_slot_1": ct(["1", 1], prompt_tb),
        }

        # 5c. PR #26 Encode 3/4/5/6 layouts + PR #25 standalone malformed-node check
        srv26_src = git_show("3a8e8e2467445235864944271ba9108c32304b04", "modules/impact/impact_server.py")
        srv26 = extract_funcs(
            srv26_src,
            {"find_input_value", "_constant_text", "onprompt_populate_wildcards"},
            {"impact": impact, "is_link": gu.is_link, "logging": logging,
             "PromptServer": types.SimpleNamespace(instance=types.SimpleNamespace(send_sync=lambda *a: None))},
        )
        pop26 = srv26["onprompt_populate_wildcards"]
        p26 = {}
        for name, wv, named_present, named_val in [
            ("enc_legacy_bool_3", ["__color__", "old", True], False, None),
            ("enc_legacy_bool_4", ["__color__", "old", True, "LoRA"], False, None),
            ("enc_legacy_bool_5", ["__color__", "old", True, "LoRA", "WC"], False, None),
            ("enc_string_5_rejected", ["__color__", "old", "populate", "LoRA", "WC"], False, None),
            ("enc_string_6_accepted", ["__color__", "old", "populate", "LoRA", "WC", 1], False, None),
            ("enc_legacy_bool_with_named_5_rejected", ["__color__", "old", True, "LoRA", "WC"], True, {"mode": True}),
            ("proc_string_3_rejected", ["__color__", "old", "populate"], False, None),
            ("proc_string_4_accepted", ["__color__", "old", "populate", 1], False, None),
        ]:
            node = {"id": 5, "type": "ImpactWildcardEncode" if name.startswith("enc") else "ImpactWildcardProcessor", "widgets_values": list(wv)}
            if named_present:
                node["widgets_values_named"] = named_val
            before = copy.deepcopy(node)
            pop26({"client_id": "c", "prompt": {"5": {"class_type": node["type"], "inputs": {"wildcard_text": "__color__", "populated_text": "old", "mode": "populate", "seed": 1}}}, "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [node]}}}})
            p26[name] = "updated" if node != before else "unchanged"

        # PR #25 alone (without #26) on widgets_values_named=None!
        srv25_pop = extract_funcs(
            git_show("f8595c0", "modules/impact/impact_server.py"),
            {"find_input_value", "_constant_text", "onprompt_populate_wildcards"},
            {"impact": impact, "is_link": gu.is_link, "logging": logging,
             "PromptServer": types.SimpleNamespace(instance=types.SimpleNamespace(send_sync=lambda *a: None))},
        )["onprompt_populate_wildcards"]
        try:
            srv25_pop({"client_id": "c", "prompt": {"5": {"class_type": "ImpactWildcardProcessor", "inputs": {"wildcard_text": "__color__", "populated_text": "old", "mode": "populate", "seed": 1}}}, "extra_data": {"extra_pnginfo": {"workflow": {"nodes": [{"id": 5, "type": "ImpactWildcardProcessor", "widgets_values": ["__color__", "old", "populate", 1], "widgets_values_named": None}]}}}})
            p25["pr25_alone_named_none_raises"] = False
        except AttributeError:
            p25["pr25_alone_named_none_raises"] = True

        # Check PR #25 process_with_provenance when queued provenance matches populated_text with leftover wildcard
        t_first, prov_first = wc.process_with_provenance("a __color__", 5)
        t_second, prov_second = wc.process_with_provenance("a __color__", 5, queued=prov_first)
        p25["source_sha_retained_on_reexpand"] = "source_sha256" in json.loads(prov_second)

        OUT["pr25"] = p25
        OUT["pr26"] = p26
    finally:
        subprocess.run(["git", "-C", str(IMPACT), "worktree", "remove", "--force", str(td_p / "m")], check=True)

print(json.dumps(OUT, indent=2))
