# Impact Pack upstream compatibility

The [historical matrix and commit inventory](https://github.com/xmarre/ComfyUI-Impact-Pack/blob/7d4992a218fafe50c2854fd61e05890c6ccfb4a7/UPSTREAM-MIGRATION.md) covers the 37 ordinary and 26 merge commits after 429d0159. [Proposal 1195](https://github.com/ltdrdata/ComfyUI-Impact-Pack/pull/1195) closed unmerged. The following decisions supersede its migration recommendations. All module paths refer to modules/impact.

## Equivalence and migration

| Old functionality | Replacement on cefd6ec120317b39b02d7ee441dca09b431014a7 | Decision |
|---|---|---|
| e6b23ca tiled inpaint and 8589528 tile controls | [832a504](https://github.com/ltdrdata/ComfyUI-Impact-Pack/commit/832a5046493959e7295ca16751b3445fda94ee29) core._DetailerTiledVAE and hook_nodes.DetailerAdvancedOptionsHook | Use native encode and decode modes. Inpaint conditioning follows encode. Disabled explicitly selects ordinary encode. Normal decode can still retry tiled on failure. |
| eb4fd4b to 0b582c3 adaptive geometry | Old ordinary encode tested a resolved positive tile size and could tile with both switches off. No equivalent adaptive schedule upstream. | Retire implicit tiling. For each old workflow explicitly decide whether to retain tiled encode or decode. |
| daf6f8d, f4fcf8c, 1745007 shrink and masks | [6eae715](https://github.com/ltdrdata/ComfyUI-Impact-Pack/commit/6eae715805d96c79c646ca3ffdb9e57ba0121ab9) snaps each working dimension after size hooks for cropping VAEs. | Supersedes drift compensation. Intentional scaling and inset masks have no equivalent. See below. |
| 7f548d1, 45101da and successors, resize and diagnostics | core._finish_detail_image returns exact crop dimensions via utils.tensor_resize. Pillow Lanczos still crosses NumPy. | Fix BF16 conversion. Retain the native interpolation and quantization. No evidence that a different filter, skipping small resizes or old logging prevents a current WSL crash. |
| 361f423, 1b93f28 and 05ad4b7, paste | Upstream ignores source alpha in RGBA colour interpolation. The old patch alone does not establish straight-alpha correctness. | Use mask times source alpha and normalize both colour contributions by output alpha. Keep destination at invalid source or mask pixels, including hidden colour under zero coverage. Clip both sides, snapshot overlapping inputs and limit temporary rows. This protects the paste destination only. Separate crop outputs can still contain invalid values. |
| 7d9db56 empty boxes and frame storage | Both FaceDetailer variants share enhance_face. The native loop repeatedly concatenates the growing image and mask batches. | Skip SAM only when there are no boxes, preserve segmentation-only overrides. Concatenate frames once in input and cycle order. This avoids guessing shapes in advance. It still retains frame tensors until assembly. No measured peak-memory claim. |
| 4d47f2d, 5bd75bb, 4f78442 WSL blur | 5b70efc, f15ddd3 and d95fdd3 fix device placement, default to CPU and change large feather geometry. | Use native mask processing. OpenCV border and sigma equivalence is unproven. |
| 61a48b1 release suppression | core.SAMWrapper AUTO stages then moves to CPU in finally. SAM2Wrapper builds separate image and video predictors on CPU, stages on demand in AUTO and releases both. Prefer GPU retains ownership. SAM3Wrapper delegates to Comfy model management. | Retire global WSL overrides. Do not unload another owner's weights. |
| e5a28dc, 201913b, 3ccbcdb offload and cleanup | core.enhance_detail copies intermediate cycle tensors to CPU, keeps final latent, calls pre_decode per output. Outstanding references can hold storage across cache clearing. | No unconditional transfer, allocator flush or synchronization. No-op cleanup and reverted experiments 59a9a82 and e12fc36 excluded. |
| f44b24f and 53cdeda arbitrary text lookup | [d246db9e](https://github.com/ltdrdata/ComfyUI-Impact-Pack/commit/d246db9e2736a7ef0edfca50b521113fc021ea2d) supports literal and direct core string constants. | Preserve explicit direct local State Manager Text Box output zero. Managed boxes require DoRA's earlier snapshot. Runtime transforms belong on populated_text. Arbitrary upstream input guessing cannot establish emitted text. |
| Wildcard save and replay | d246db9e writes both representations. | Keep validation and narrowly scoped legacy repair in #26. Keep provenance and scoped feedback in #25. Upstream parser, random stream and linked seed cache stay in place. |

## Moving saved workflows

Work from a copy before opening and resaving. The saved layouts of FaceDetailer and FaceDetailerPipe through tiled_decode match. The removed tail, in order, is post_detail_shrink, post_detail_shrink_scale, force_adaptive_tiled_encode, tile_size and tile_overlap. DetailerForEach, its Pipe and AutoRetry only lose the first two. AutoRetry keeps max_retries in its required section. Compare named values with the corresponding trailing controls first. Resolve disagreements and connected controls explicitly. Do not strip arbitrary trailing values from unknown layouts.

1. For ordinary encode and decode use disabled on Detailer Advanced Options Hook or inherit with both native switches off. Connect the hook to detailer_hook, combining any existing hook through DetailerHookCombine. For a pipe, supply the hook where the pipe is constructed. Keep return_by_cycle_step and return_upscaled_crops off for the original output layout.
2. Select tiled separately for each desired path. Set vae_tile_size to a supported positive size (64 to 4096, step 64) and vae_tile_overlap in pixels (step 32, effective maximum one quarter of size). Inherit with tiling enabled uses 512 and 64. Old zero meant automatic, new zero overlap means none. Explicit size could enable old encode without enabling decode. For automatic or out-of-range settings choose and qualify a fixed pair for each crop workload. No universal pair reproduces the former heuristic.
3. For drift compensation leave shrink off. If shrink was an artistic transform, keep the original file with the archived matching branch set for exact rendering. To migrate manually, scale the refined crop about the detected face centre and transform its mask in the same coordinate system before compositing. Preserve any mask-only inset at small sizes. Compare resulting image, alpha and mask with the saved render. Native FaceDetailer reports original detection masks. Do not resave over an intentional-shrink workflow assuming equivalent output.
4. Processor text stays at output 0. Output 1 carries provenance. Encode retains its existing output indices. The Processor keeps prompt and unique_id and adds hidden provenance. Transient receipts are removed before caching. Full legacy snapshots with matching template and seed and the positional reproduce versus named populate signature can be repaired. Ambiguous layouts remain untouched. Reproducible saved text does not reconstruct missing historical spans. Use a fresh population with known definitions to obtain a record.
5. The pre-seed boolean Encode layout had three fields (7a80d0b3), a selector followed (8125cbb), then seed (1c2974c4) and the second selector (6391fcb). By af1ef7e4 the string-mode layout required six. Keep the short exception only for boolean mode without a named map. Do not guess missing modern seeds.

## Hardware qualification

On the target WSL system compare the same frozen input and seeds on the archived stack and the synchronized overlays. Record crop dimensions, selected tile arguments and masks. Compare ordinary and inpaint encode, disabled and explicitly tiled, with rectangular off-centre crops and multiple cycles. Check seams and scale against a known render. With empty then nonempty detections repeat AUTO, CPU and Prefer GPU for SAM and SAM2 image/video switching and interrupt one active run. Observe SAM3 via the model manager. Record live and reserved CUDA peaks, host RSS, device transfer bytes, allocator retries and warm latency separately. Use the same model residency at the start of each comparison. Only investigate release suppression or CPU latent staging if repeated transfers or sustained memory pressure are observed. CPU tests do not establish native GPU quality, WSL stability or speed.

## Published trees and recovery

All six Impact patches are siblings of upstream Main. The independent trees for #25 then #26 and #26 then #25 both produced ef1b082bb63824d6500df8bc4f94dc5f2f01f3da. All six patches in forward and reverse order produced f0779649eb7a9c4f5787aa83b2bbfbcd9120a209.

| Repository and scope | Published commit | Base |
|---|---|---|
| Impact #25 | f8595c01710378f3676cb0b44ae81345543449a9 | cefd6ec120317b39b02d7ee441dca09b431014a7 |
| Impact #26 | 3a8e8e2467445235864944271ba9108c32304b04 | cefd6ec120317b39b02d7ee441dca09b431014a7 |
| Impact #27 paste | 2d680710fec14145c2feeb68c9ce28aee2400aed | cefd6ec120317b39b02d7ee441dca09b431014a7 |
| Impact #30 batch | aafe79f350fa30bcba43e16c538be7ec177901c6 | cefd6ec120317b39b02d7ee441dca09b431014a7 |
| Impact #28 SAM | 5b0168c9de5a25f189b9b47a841e214280923703 | cefd6ec120317b39b02d7ee441dca09b431014a7 |
| Impact #29 BF16 | b9864d76192f6ff2a71faa9ea84990abffd35899 | cefd6ec120317b39b02d7ee441dca09b431014a7 |
| DoRA #96 | cc9a4b4ae33dff8ac73ef46da323214202c7343b | 0b4e7afb0cec4a4ac5b35a2dedd2c398aaa2a1b3 |
| SLRD #33 | 123b63185d17dff9de1bf61c7aae90c3d261de6e | adb912b3c63dbbd8e7adc87e061e2fa1f361a865 |

Rollback requires restoring the matching Impact set together. The original GitHub branches are checkpoint/upstream-migration-20261222- followed by the identifier in each repository. Disable new overlays when using the old Main. Restore companion test pins together with the old Impact companion when rolling back CI.

| Checkpoint suffix | Original revision |
|---|---|
| Main | 526239737a886d1b0d86f03cefc88a1c06e50e3c |
| 25 | 02767889b0ce80c0621027ad83d122474035458a |
| 26 | 5ebb4506ffc3a2db299cf444b07f90c4a8e1ba0f |
| 96 | 34ab1bf2d60f057320dc71863139ddf0640025f3 |
| 33 | f0a2c669b7329db1f9e0c50fef353c0362ddf646 |

## Validation boundaries

- CPU ComfyUI 87b827bc5bc663ab43a4f183ae63f0f7dd419365, frontend 1.63.0. Chromium loaded four source graphs and their reserialized copies. The four wildcard fields matched in all cases. Other missing custom nodes were not executed. In-memory inspection of 44 historical graph layers changed 36 stale records once. Separate synthetic queue, PNG import and requeue reproduced original text and record after a definition change. Fresh populate took the new value. The image input was varied to avoid cached SaveImage output.
- Processor provenance and save guards passed 74 Python cases, feedback, restore and seed controls passed 36 JavaScript cases. Native parser regressions passed 113 cases. Real cache and link integration passed 21 cases after adding local Text Box coverage. A changed provenance seed can invalidate Processor caching even for identical text.
- DoRA contract passed five cases on each of historical upstream 429d0159, current upstream, #25, #26 and combined. DoRA bridge passed 13 selected cases. SLRD target tests passed 49 on #33 and 51 on #29–33. Semantic execution used DoRA #95–98, SLRD #29–33 and Impact with the real queue and deterministic test encoder. Local and managed selections agreed, color and gain respected cache boundaries, stale submissions failed closed. Separate queued tests rejected crossed producers and stale templates. Older DoRA proposals #80, #83 and #84 are outside this stack. Applying #80 directly to current DoRA main conflicts before the current overlays.
- Native detailer VAE, geometry, advanced options and masks passed 167 cases initially, with five accelerator skips. Twelve missing-fixture failures passed with digest-verified upstream tutorials. Combined checks also passed two SAM cases, two BF16 cases and both three-frame, three-cycle tests. A corrected paste fixture covers both target pixels. Final paste and affected cycle selection passed 209 cases, including 195 paste cases. Counts overlap. Model and sampler doubles establish routing and geometry, not model output fidelity.
- No default release suppression, pre-decode offload or cache flush. A real upstream consideration is exposing parser edit callbacks so provenance providers can consume the actual substitutions without maintaining a parallel grammar. Current hooks observe edits directly. A second parse would not reliably reproduce choices, repeated text or nested expansion identity.


## Publication verification

Fork Main and upstream Main both resolved to cefd6ec120317b39b02d7ee441dca09b431014a7. GitHub reported all eight PRs open and mergeable, one commit each. Fetching production pull request refs and merging them independently reproduced both tree IDs above in both directions. The matched Main and PR checkpoints remain separate from the migrated refs.

DoRA #96 isolates its test stubs with per-key restoration. Restoring all of sys.modules unloaded native NumPy modules under the focused CI installation. The replacement passed all five contract cases in each of five configurations with automatic plugin loading disabled and warnings treated as errors. No DoRA production code changed. SLRD #33 retains its tokenizer changes and adapts the companion harness and pins.

| PR | Mirror branch in the same repository |
|---|---|
| Impact #25 | mirror/migrate-a-v3 |
| Impact #26 | mirror/migrate-b-v3 |
| Impact #27 | mirror/migrate-alpha-v3 |
| Impact #28 | mirror/migrate-sam-v2 |
| Impact #29 | mirror/migrate-resize-v2 |
| Impact #30 | mirror/migrate-batch-v2 |
| DoRA #96 | mirror/migrate-d-v4 |
| SLRD #33 | mirror/migrate-s-v3 |

The native Impact base is also pinned by mirror/impact-upstream-20261222. For ComfyUI Patcher use both #25 and #26 for provenance and persistence. The four additional overlays are independent. #27 fixes compositing, #28 avoids unnecessary SAM work, #29 covers the BF16 conversion and #30 changes batch assembly. The test-only DoRA change does not add a runtime dependency. Existing SLRD and DoRA semantic overlay dependencies remain in place.
