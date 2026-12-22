# Independent Hostile Review — Impact Pack Upstream Migration

**Review date:** 2026-12-22  
**Reviewer:** Antigravity (independent source, git-topology, CI, and adversarial PyTorch/Python/JS review)  
**Scope:** Synchronized `xmarre/ComfyUI-Impact-Pack` `Main` (`cefd6ec120317b39b02d7ee441dca09b431014a7`), Impact PRs #25–#30, companion PRs `DoRA #96` and `SLRD #33`, and [`MIGRATION-QUALIFICATION.md`](https://github.com/xmarre/ComfyUI-Impact-Pack/blob/69405b1db3f099aaad66c3055b9ff3f9b47ea6c3/MIGRATION-QUALIFICATION.md).  
**Production modifications:** None. No PR comments, reviews, subscriptions, or schedules created.

---

## Executive Verdict

**Suitable for controlled production-stack testing** (with the explicit hardware/WSL2 qualification gates listed in Section 6).  
**No P0, P1, or P2 defects were found.** Several real **P3** defects/nuances were independently reproduced (detailed below).

| PR / Target | Head SHA | Verdict | Highest Finding |
|---|---|---|---|
| **Impact #25** (provenance & scoped feedback) | `f8595c01` | **Ready (pair with #26 for malformed-node safety)** | P3 (standalone `widgets_values_named=None` raises `AttributeError`; `source_sha256` carried on re-expand) |
| **Impact #26** (atomic validation & legacy restore) | `3a8e8e24` | **Ready** | None beyond upstream/schema notes |
| **Impact #27** (straight-alpha `tensor_paste`) | `2d680710` | **Ready (with minor P3 hardening options)** | P3 (`0.0 * NaN = NaN` poisons opaque `fg` over `NaN` `bg`; `float64` mask downcast on resize; silent skip / no preview-crop repair) |
| **Impact #28** (empty-detection SAM skip) | `5b0168c9` | **Ready** | P3 (scope limited to `FaceDetailer`; `detectors.py` callers still invoke `make_sam_mask` unconditionally) |
| **Impact #29** (BF16 Pillow conversion) | `b9864d76` | **Ready** | P3 (`.float()` runs before `.cpu()`; other `.numpy()` sites still fail on BF16) |
| **Impact #30** (single batch assembly) | `aafe79f3` | **Ready** | P3 note (eliminates `N-2` intermediate reallocations, **not** final-step `~2N` peak VRAM) |
| **DoRA #96** (contract test + pins) | `cc9a4b4a` | **Ready** (CI `6/6` passed) | P3 (test stub `is_link` accepts `float` slot index) |
| **SLRD #33** (native Qwen `untokenize` + pins) | `123b6318` | **Ready** (CI `2/2` passed) | None |
| **Combined `#25–#30` overlay (`f0779649`)** | tree `f0779649` | **Ready for controlled WSL/GPU qualification** | `#25` depends on `#26` for malformed-node protection; `#27–#30` are independently removable |

---

## 1. Verified Topology, Dependency Pins, CI & Rollback Refs

All verified directly via `git` and `gh`:

- **`origin/Main` == `upstream/Main` == `cefd6ec120317b39b02d7ee441dca09b431014a7`.**
- All six Impact PRs are **open, `MERGEABLE`/`CLEAN`, exactly 1 commit each, parent `cefd6ec120317b39b02d7ee441dca09b431014a7`**.
  - Draft states: `#25`, `#26`, `#96` are `isDraft: true`; `#27`, `#28`, `#29`, `#30`, `#33` are `isDraft: false`.
- **Both merge orders match verbatim:**
  - `#25 → #26` and `#26 → #25`: `ef1b082bb63824d6500df8bc4f94dc5f2f01f3da`
  - `#25–#30` forward and `#30–#25` reverse: `f0779649eb7a9c4f5787aa83b2bbfbcd9120a209`
- **Companion pins & CI (verified directly):**
  - `DoRA #96` (`cc9a4b4a`, parent `0b4e7afb`): pins Impact `f8595c01` (PR #25) in `.github/workflows/tests.yml:101`. Run [`51153613878`](https://github.com/xmarre/ComfyUI-DoRA-Dynamic-LoRA-Loader/actions/runs/51153613878): **`6/6` jobs `success`**.
  - `SLRD #33` (`123b6318`, parent `adb912b3`): pins Impact `f8595c01` at both `.github/workflows/krea2-tests.yml:170` and `:264`, and ComfyUI `c6350a83` (`_comfy_native_qwen`). Run [`51153072912`](https://github.com/xmarre/ComfyUI-ScaleLockedResidualDiffusion/actions/runs/51153072912): **`2/2` jobs `success`**.
- **Rollback checkpoints (all 5 verified via `git` / `gh api`):**
  - `checkpoint/upstream-migration-20261222-Main` → `526239737a886d1b0d86f03cefc88a1c06e50e3c`
  - `checkpoint/upstream-migration-20261222-25` → `02767889b0ce80c0621027ad83d122474035458a`
  - `checkpoint/upstream-migration-20261222-26` → `5ebb4506ffc3a2db299cf444b07f90c4a8e1ba0f`
  - `checkpoint/upstream-migration-20261222-96` → `34ab1bf2d60f057320dc71863139ddf0640025f3`
  - `checkpoint/upstream-migration-20261222-33` → `f0a2c669b7329db1f9e0c50fef353c0362ddf646`
- **No publication/rollback/topology defects found.** (Note: Impact Pack itself has no GitHub Actions workflows on PRs.)

---

## 2. Per-PR Source Audit & Severity-Ranked Findings

### PR #25 — Wildcard Provenance & Scoped Feedback (`f8595c01`)
- **Independently verified:**
  - Exact output & span integrity across 50 seeds with nested wildcards, `{a|b}` options, and `2#__color__` quantifiers (`rng_and_span_50_seeds_ok: true`).
  - **`State Manager Text Box` fix** (`modules/impact/impact_server.py:623-630`) matches `dora/nodes.py:6195-6245`:
    - Uncontrolled absent `state_control` → resolves literal `text`.
    - Uncontrolled `state_control: None` → resolves literal `text`.
    - Linked `state_control: ["9", 0]` → `None` (deferred to DoRA bridge).
    - Linked `text: ["8", 0]` → `None`.
    - Empty-string `state_control: ""` → `None` (fails closed).
    - Output slot `1` → `None`.
  - Hidden `wildcard_provenance` and transient `wildcard_feedback_id` widgets (`js/impact-pack.js:1073-1099`) use `serialize = false`, keeping workflow layouts untouched; receipt is popped before execution/cache key computation (`impact_server.py:649`).
- **Findings:**
  - **[P3 — Behavioral coupling / standalone defect]** `pr25_alone_named_none_raises: true`: without PR #26, `impact_server.py:735-737` inherits upstream `d246db9e`'s unguarded `node["widgets_values_named"].update(...)`, raising `AttributeError` when `widgets_values_named` is `None`. Fixed automatically when paired with PR #26 (`ef1b082b`).
  - **[P3 — Semantic subtlety]** `source_sha_retained_on_reexpand: true`: when `process_with_provenance` runs with `queued` matching `text` and `text` still contains an unexpanded wildcard token (`result != text`), `source_sha256` from `queued` is carried forward onto the newly expanded record. Defensible if `source_sha256` means "original template," worth being aware of.

### PR #26 — Atomic Persistence Validation & Historical Restoration (`3a8e8e24`)
- **Independently verified:**
  - Historical `ImpactWildcardEncode` commits confirmed verbatim: `7a80d0b3` (3-field bool), `8125cbb` (4-field bool + LoRA), `1c2974c4` (5-field bool + LoRA + seed), `6391fcb` (6-field bool + LoRA + WC + seed), `af1ef7e4` (6-field string mode).
  - All 8 adversarial layout probes passed: `enc_legacy_bool_{3,4,5}` updated; `enc_string_5` rejected; `enc_string_6` accepted; `enc_legacy_bool_with_named_5` rejected; `proc_string_3` rejected; `proc_string_4` accepted.
  - `js/wildcard-restore.js` immutably replaces `widgets_values_named` only when template, integer seed (`Encode` idx `5`, `Processor` idx `3`), `named.mode === "populate"`, and `values[2] === "reproduce"` all agree.
  - Retains upstream `d246db9e` forward dual write cleanly without duplicating it.
- **No P0–P3 defects found.** (Minor note: `js/wildcard-restore.js` leaves subgraph nodes untouched, matching upstream queue handler scope.)

### PR #27 — Straight-Alpha `tensor_paste` (`2d680710`)
- **Independently verified in PyTorch `2.16.0+cpu`:**
  - Straight-alpha Porter-Duff source-over is exact: transparent white over opaque black at `mask=1` → `[0, 0, 0, 1]`; partial alpha (`a_s=0.2, a_d=0.5`) max err `2.98e-8`; zero output alpha keeps hidden destination RGB `[0.3, 0.6, 0.9, 0.0]`.
  - Negative coords (`(-2, -1)` → `0.4375`), self-aliasing (`self_alias_exact: true`), grayscale no-op, batch mismatch `ValueError`, `(n=3, m=1, mask=3)` broadcast, chunk boundary at row 512 (`chunk_seam_max_err: 0.0`), clamped `fg_a > 1` / `mask < 0`, `uint8`, `bfloat16`, empty batch (`n=0`): all exact.
- **Findings (all P3):**
  - **[P3 — IEEE 754 `0 * NaN` propagation]** Independently reproduced: when destination `bg` contains `NaN` (in RGB or alpha) and a **valid opaque** foreground pixel (`a = 1.0`) is pasted over it, `bg * 0.0 = NaN` poisons the output:
    - `opaque_fg_over_nan_bg_rgb_val = [nan, 0.6, 0.7, 1.0]`
    - `opaque_fg_over_nan_bg_alpha_is_nan = true`
    - `opaque_rgb_over_nan_bg_rgb_is_nan = true`
    - *Minimal fix (optional):* `torch.where(remaining > 0, bg[..., :3] * remaining, 0)` (and guard `alpha`).
  - **[P3 — Precision / interpolation]** Resizing a `float64` mask casts to `.float()` (`float64_mask_resize_err: 9.48e-9`). Also a single `NaN` corner in a resized `2×2 → 4×4` mask spreads across `9/16` pixels under bilinear interpolation (`mask_resize_nan_kept_count: 9`), silently keeping `bg` over those 9 pixels.
  - **[P3 — Retired repair semantics]** Unlike old fork `5262397`'s `_impact_repair_detailer_image`/`_mask`, PR #27 skips invalid `fg`/`weight` pixels silently (no warning log with `bad/total` count) and does not repair `enhanced_image` inside `result_cropped_enhanced` before returning preview crops.

### PR #28 — Empty-Detection SAM Skip (`5b0168c9`)
- **Independently verified (source):**
  - Upstream `core.make_sam_mask` (`cefd6ec:core.py:910-914`) calls `sam_obj.prepare_device()` unconditionally before looping `segs[1]`.
  - PR #28 skips both `make_sam_mask` and `segs_bitwise_and_mask` in `FaceDetailer` when `len(segs[1]) == 0`, preserving the `(shape, [])` contract without falling through to `elif segm_detector`. `FaceDetailerPipe` delegates to `FaceDetailer.enhance_face`.
- **Finding:**
  - **[P3 — Incomplete caller coverage]** `modules/impact/detectors.py:49,77,241,469` still call `core.make_sam_mask` / `make_sam_mask_segmented` without an empty-`segs` guard. (Outside PR #28's stated `FaceDetailer` scope.)

### PR #29 — BF16 Pillow Conversion (`b9864d76`)
- **Independently verified in PyTorch `2.16.0+cpu`:**
  - Upstream `tensor2pil` crashes (`TypeError`) on `torch.bfloat16`.
  - PR #29 matches `fp16` and `fp32` (`[0, 127, 255]`), clips out-of-range values (`[0, 255, 63]`), and preserves `RGBA` mode.
- **Findings (all P3):**
  - **[P3 — Unnecessary GPU FP32 allocation]** `image = image.float()` executes **before** `.cpu()`. On CUDA, `image.cpu().float()` avoids allocating FP32 VRAM and halves PCIe transfer volume.
  - **[P3 — Remaining BF16 `.numpy()` sites]** `utils.py:178` (`to_numpy`), `utils.py:212` (`tensor2numpy`, verified `TypeError`), and `core.py:917` (`make_sam_mask`) still lack BF16 conversion.

### PR #30 — Single Batch Assembly (`aafe79f3`)
- **Independently verified in PyTorch `2.16.0+cpu`:**
  - Exact equivalence to iterative `torch.cat` for empty (`None`), single (zero-copy, same tensor identity), multi (`torch.cat`), and mismatched spatial shape (`RuntimeError`).
  - **Memory-claim discipline:** Eliminates `N-2` intermediate reallocations, copies, and allocator fragmentation, **but** final-step live peak remains `~2N` (list holds all `N` frames while `torch.cat` allocates the `N`-frame result). This does **not** prove lower peak VRAM than step `N` of iterative concatenation.

---

## 3. Companion PRs & Overlay Independence

### Companion PRs
- **`DoRA #96` (`cc9a4b4a`):** Test-only change (`+79 / -26`). Replaced wholesale `sys.modules` restoration with `monkeypatch.setitem` per stub key. **Independently reproduced in a single pytest process** with `numpy` tests before and after (`7 passed`, zero stale stubs in `sys.modules`, no `numpy` reload error). Minor P3: test stub `is_link` accepts `float` slot index (ComfyUI expects `int`).
- **`SLRD #33` (`123b6318`):** Switches `krea2_semantic.py` from `hf.convert_ids_to_tokens` to native `tokenizer.untokenize(pairs)` with strict length, tuple, pair-equality, and non-empty string checks, and updates pins to Impact `f8595c01` and ComfyUI `c6350a83`.

### Overlay Independence Analysis
- File overlaps across PRs #25–#30:
  - `modules/impact/impact_pack.py`: `#25` (~2785–2813), `#28` (~859–866), `#30` (~915–945, ~1811–1854) — **disjoint functions**.
  - `modules/impact/utils.py`: `#27` (`tensor_paste`), `#29` (`tensor2pil`) — **disjoint functions**.
  - `modules/impact/impact_server.py`: `#25` and `#26` — **shared block (`~693–739`)**.
- **Behavioral independence:** `#27`, `#28`, `#29`, and `#30` are truly independent and individually removable. `#25` relies on `#26` for malformed-node protection (`widgets_values_named=None` crashes `#25` alone); `#26` operates cleanly without `#25`.

---

## 4. Historical Functionality Retirement & Saved-Workflow Compatibility

- **Widget schemas (`5262397` vs `cefd6ec`):**
  - `FaceDetailer`, `FaceDetailerPipe`: removed 5 trailing controls (`post_detail_shrink`, `post_detail_shrink_scale`, `force_adaptive_tiled_encode`, `tile_size`, `tile_overlap`). Retained widget ordering — including `max_retries` (`AutoRetry`) — is unchanged; `feather` and `noise_mask_feather` max raised `100 → 1024`.
  - `DetailerForEach`: removed 2 trailing controls (`post_detail_shrink`, `post_detail_shrink_scale`).
  - *Note:* The 4 original migration artifacts contained no `FaceDetailer` nodes (handoff-reported); FaceDetailer compatibility relies on schema inspection and synthetic fixtures, not historical workflow replay.
- **Retired fork behaviors adjudication:**
  - **WSL memory overrides / release suppression / forced CPU latent staging / no-op cleanup:** Appropriately retired pending actual RTX PRO 6000 / WSL2 empirical evidence. No demonstrated regression; **unqualified hardware risk** until tested.
  - **Forced adaptive tiling:** Rightly retired (previous disable control was ineffective, verified earlier in `5262397:utils.py:850-860`). Saved workflows expecting automatic `tile_size=0` / `tile_overlap=0` must migrate to explicit Advanced Options Hook settings.
  - **Post-detail shrink:** Drift-compensation role superseded by upstream `#1278` (`6eae7158`). Intentional artistic shrink requires explicit crop/mask transform or archived checkpoint `5262397`.
  - **Nonfinite crop repair:** Moved from pre-paste warning+clamp+fallback into `tensor_paste` silent pixel fallback (see PR #27 P3 notes above).
  - **PIL resize SIGFPE workaround / OpenCV CPU resize:** Retired (BF16 portion preserved in PR #29). Hardware/runtime risk on extreme crop sizes remains unqualified.

---

## 5. Evidence Provenance Matrix

| Claim / Result | Classification |
|---|---|
| Topology, single-commit parents, `origin/Main == upstream/Main == cefd6ec`, merge trees `ef1b082b`/`f0779649`, rollback refs | **Independently verified** |
| DoRA CI `6/6` (`51153613878`) & SLRD CI `2/2` (`51153072912`), `f8595c01` pins | **Independently verified** |
| `test_wildcard_provenance.py` (`43`), `test_wildcard_saved_values.py` (`31`), all 3 JS suites (`36/36` with `node --experimental-vm-modules --test`), `DoRA #96` + `numpy`/stale-stub isolation (`7`) | **Independently executed** |
| Adversarial PyTorch probes for PR #27 (incl. `0 * NaN` finding), #28, #29, #30; PR #25 50-seed RNG/span + `Text Box` + standalone `named=None`; PR #26 `Encode` 3/4/5/6 | **Independently reproduced** |
| `FaceDetailer`/`FaceDetailerPipe`/`DetailerForEach` schema diff, `make_sam_mask`, `detectors.py`, `utils.py` `.numpy()`, `dora/nodes.py` `StateManagerTextBox` | **Source-confirmed** |
| `test_paste_alpha.py` (`195`), `test_face_sam_empty.py`, `test_resize_bf16.py`, `test_detailer_advanced_options.py` (require `IMPACT_COMFY_ROOT`), 4 original workflow browser runs, ComfyUI `87b827bc` queued execution | **Handoff-reported (not re-executed here)** |
| RTX PRO 6000 Blackwell / WSL2 VRAM peak, CUDA transfer bytes, SAM/SAM2/SAM3 residency/cancellation, Krea 2 image quality, FaceDetailer real-render seams | **Unqualified hardware boundary** |

---

## 6. Smallest Decisive Installed-Stack Qualification Experiments

Run on the target RTX PRO 6000 Blackwell / WSL2 stack using a frozen input image, mask, and seed comparing archived (`5262397` + `#25/#26` checkpoints) vs synchronized (`cefd6ec` + `#25–#30`):

1. **Ordinary vs explicit-tiled inpaint encode** on a rectangular off-center crop (e.g., `957×1200`), recording selected tile/overlap arguments, latent size, paste seams, and scale alignment against a known render.
2. **SAM / SAM2 residency & cancellation sweep:** Run empty → nonempty detections under `AUTO`, `CPU`, and `Prefer GPU`; switch image/video predictors; interrupt one active run. Check VRAM release, errors, and subsequent run stability.
3. **3-frame × 3-cycle `FaceDetailer` memory profile:** Record `torch.cuda.max_memory_allocated()`, `max_memory_reserved()`, host RSS, allocator retries, and warm wall-clock latency with matched starting residency.
4. **Saved-workflow smoke check:** Load one real workflow containing `FaceDetailer` (with `AutoRetry` / `max_retries`), one with `ImpactWildcardProcessor`, one with `ImpactWildcardEncode`, and one with a linked uncontrolled `State Manager Text Box` → confirm widget restoration, queue execution, and PNG/sidecar replay.
