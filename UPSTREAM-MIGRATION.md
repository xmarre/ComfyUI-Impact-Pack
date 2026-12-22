# Impact Pack compatibility and upstream migration

## Decision

Use upstream as the next integration base. Keep the existing deployment base until compatibility tests pass. A bulk merge conflicts in all five paths changed on the fork. Including provenance adds a sixth conflict in wildcards.py. The release risk comes from different semantics even where merging text succeeds.

| Reference | Revision |
|---|---|
| Common ancestor | 429d0159ad429e64d2b3916e6e7be9c22d025c3c |
| Fork Main | 526239737a886d1b0d86f03cefc88a1c06e50e3c |
| Upstream Main | cefd6ec120317b39b02d7ee441dca09b431014a7 |

Fork history includes 37 ordinary commits and 26 merges. The net delta is 1,172 insertions and 162 deletions in .gitignore and four modules under modules/impact. Upstream has 215 exclusive commits. The earliest changes addressed visible patch enlargement and mask alignment. Later changes addressed VAE memory, resize failures, device transfers and wildcard feedback. [The maintainer closed the proposal without merging it](https://github.com/ltdrdata/ComfyUI-Impact-Pack/pull/1195#issuecomment-6877384650). The closing rationale covers only part of the final branch.

## Functional equivalence

Paths below refer to modules/impact at the pinned revisions. Decisions concern future ports. Current deployed behavior stays intact.

| Fork change | Evidence and classification | Migration |
|---|---|---|
| Tiled inpaint, e6b23ca | Equivalent routing in [832a504](https://github.com/ltdrdata/ComfyUI-Impact-Pack/commit/832a504). core.enhance_detail passes _DetailerTiledVAE into both conditioning encodes. The fork proxy calls vae.encode_tiled directly. | Adopt upstream routing. Compare actual arguments for older VAE interfaces. |
| Direct tile controls, 8589528 and follow-ups | Superseded for new graphs. hook_nodes.DetailerAdvancedOptionsHook controls encode and decode separately. Inherit uses 512/64 when enabled. Explicit overlap is limited to one quarter of size. Fork accepts up to size minus one. Zero means automatic on the fork. | Translate old controls explicitly. Preserve existing hook composition and legacy input indices. An explicit size can enable encoding on the fork but does not enable decoding. |
| Adaptive encode and decode, eb4fd4b through 0b582c3 | Required for exact legacy replay, incompatible as a global default. utils.to_latent_image resolves positive geometry before checking tile_size > 0. Thus ordinary encoding remains tiled even with both switches off. Inpaint tests unresolved controls instead. FaceDetailer defaults force_adaptive_tiled_encode to true. | Select legacy geometry by crop only for migrated workflows. Use upstream inherit defaults for new workflows. Never infer mode from tiled_encode alone. |
| Post shrink and corrected masks, daf6f8d, f4fcf8c, 1745007 | [6eae715](https://github.com/ltdrdata/ComfyUI-Impact-Pack/commit/6eae715) supersedes drift compensation. core.enhance_detail snaps dimensions after the size hook when crop_input is true. At ratio 16, 957 becomes 944 before resampling. A uniform 0.995 factor cannot undo unequal per-axis stretch. | Keep an explicit legacy path for intentional shrink, including tiny mask-only insets and output mask from new_segs. Upstream uses original segs. Never silently apply both corrections. Check crop_input false and tiny sizes. |
| Resize and diagnostics, 7f548d1, 45101da, 2bbcb49, 361f423, cccdde2, 8796696 | Insufficient evidence to retire the crash workaround. Upstream _finish_detail_image still calls utils.tensor_resize with an RGB PIL Lanczos path. Fork bypasses interpolation within 16 pixels and otherwise uses area or bilinear, with CPU OpenCV and float conversion for bfloat16. | Isolate the final resize. Test pad versus genuine scale changes, off-centre crops and repeated runs. Avoid a global filter change. Drop diagnostic logging when no longer needed. |
| Chunked paste and alpha, 361f423, 1b93f28 | Required and separable. Fork chunks from 4 million region pixels. Upstream blends RGBA colours by mask even when source alpha is zero. | Port transparent-source handling and bounded temporaries separately. Test semi-transparent destination and source, partial masks and aliasing. Neither simple formula establishes full straight-alpha correctness. |
| Nonfinite crop/mask guard, 05ad4b7 | Required and separable. Upstream paste still evaluates masked arithmetic. Zero times NaN propagates. | Preserve source pixels at invalid positions and test every output including AutoRetry. Avoid whole-frame scans. |
| WSL blur, 4d47f2d, 5bd75bb, 4f78442 | Partial replacement. 5b70efc fixes device assignment, f15ddd3 defaults to CPU and d95fdd3 changes large-radius feather. Fork uses WSL OpenCV by default. | Compare border, radius, sigma, dtype and device before retiring the alternative. Preserve the existing opt-out until validated. |
| WSL SAM release, 61a48b1 and follow-ups | Unresolved and incompatible as a wholesale port. Fork suppresses automatic release on WSL unless IMPACT_WSL_RELEASE_SAM_DEVICE is set. Upstream c6cc22f and 6d8d687 separate SAM2 image/video predictors and device modes and support SAM3. | Preserve upstream ownership and finally blocks. Test CPU, AUTO, Prefer GPU, cancellation and repeated switching. Retention can avoid transfers while increasing residency. |
| Empty detections and batch buffers, 7d9db56 | Still required. Upstream FaceDetailer calls make_sam_mask before the empty check. It prepares the device and converts the frame. Upstream repeatedly concatenates batches. | Port the zero-box skip independently. Keep segmentation-only overrides. Adapt preallocation to cycle outputs and hook size changes before enabling. |
| Frame cleanup and latent movement, e5a28dc, 201913b, 3ccbcdb | No-op cleanup calls are obsolete. CUDA samples still move to CPU before decode with a cache release in the fork. Upstream can retain cycle_latents and invokes pre_decode on each. | Measure peak allocated and reserved memory, host transfer volume and repeated latency before adding any offload. Outstanding aliases can keep storage live. Never insert unconditional device synchronization. |
| Reverted scale guard and resize experiments, 5a6168a, 65bd1ae, 01e1afa | Obsolete. 59a9a82 and e12fc36 reverted these changes. | Exclude. Keep upstream repository ignore rules. |
| Linked wildcard resolution, f44b24f and 53cdeda | Incompatible. Fork traverses likely input names and can fall back to populated text. Upstream d246db9e resolves literal or core string constants, defers other inputs and handles static seed caching. | Preserve known managed templates through an explicit adapter. Avoid treating arbitrary upstream inputs as executed outputs. Check mapped lists, cache identity, fixed mode and random-state isolation (5f24064). |
| Wildcard saved values and provenance overlays | The forward dual write exists in d246db9e. Validation, old-file repair, expansion spans and submission-scoped feedback remain needed. | Harden the existing update once. Rebuild provenance on the upstream parser and keep processed text at index 0 and provenance at 1. Preserve hidden inputs, strip receipts before caching and bind the record to the exact output text. |

## Direct checks and cutover gates

Extracted functions from both pinned trees ran on CPU. With a recording VAE encoder and both switches false, fork crops 800×800, 1000×1500 and 1500×2000 requested 512/64, 256/32 and 128/16. Upstream selected no tiles with inherit disabled, 512/64 with inherit enabled, and 128/32 for explicit 128/64. A fully transparent white pixel pasted onto opaque black at mask 1 stayed black on the fork and became white upstream. These checks establish dispatch and arithmetic only.

1. Stage an upstream-based integration branch. Keep the archived fork and paired overlay heads available as a set. Record existing node schemas including FaceDetailerPipe, DetailerForEach and AutoRetry. Test positional-only, named and mixed workflows. Add explicit schema translation before deleting old controls.
2. Port independent correctness fixes first. Test zero detections, segmentation overrides, nonfinite crops and alpha. Qualify WSL memory policies separately with real hardware and representative VAE and SAM models. Check crop geometry and mask alignment at ratios 8 and 16.
3. Build two sibling overlay candidates from the same integration base. Test each alone and both merge orders. Run the existing wildcard contract against the new parser, including linked seeds, one-shot reload, stale feedback, changed definitions and downstream record validation. Keep direct core constants separate from managed linked text.
4. Only promote after confirming package paths, node discovery, extension loading and the complete Patcher stack. Preserve the old fork as an ancestor via a reviewed integration merge or keep a separate upstream tracking branch. Prepare both one-commit replacements before switching the common base. Pause deployment during multi-ref updates and verify all refs before resuming. Roll back the base and overlays together if any gate fails.

## Fork commit inventory

The list includes merge commits to expose original branch relationships and reversions.

```text
daf6f8d12392ca7e3a75796b0296cd906cee1a2b Add optional post-detail shrink for detailer outputs
12ea40ae025d7a635c5a4f2b0e77687fce04409b Merge pull request #1 from xmarre/codex/apply-clean-shrink-only-pr-patch
f4fcf8ca60768d26ec8696af48e4c778d2c1d984 Fix FaceDetailer mask to use updated detail segments
6a61c04a83fa525c499a8c652f318189d7ebabe8 Merge pull request #2 from xmarre/codex/fix-mask-generation-in-facedetailer
7f548d116ec0f059bf67bfbee31162620e164b07 Diagnose enhance_detail resize
2fb65fb010167a26602c43e03862f2e6ea6fd06d Merge branch 'Main' of https://github.com/xmarre/ComfyUI-Impact-Pack into Main
e6b23ca8687822037bcbb6ab56eb700757d23d9c Respect tiled VAE encode in FaceDetailer inpaint
7d00b7f5a6ffa85d7aa4b9058109919d4b82ce9f Merge pull request #3 from xmarre/codex/face-detailer-vae-tiled-encode
eb4fd4b451e8aa9a583db641ec32a991a0360df3 Auto-switch FaceDetailer VAE encode to adaptive tiling
a9038f2a1f3669f3a65c3dfcb8794ab89b35b446 Guard tiled encode overlap kwarg for older ComfyUI
72d065243ac0ce8ab5289f0ed40f3864312064ac Merge pull request #4 from xmarre/codex/facedetailer-auto-tiled-vae
9731b6e443cd427b81b2aa8d7310447dbc4946df Fix FaceDetailer adaptive tiled encode fallback
bf62ce91d67fd2d0f5545cbdd672a0a45a183df1 Restore legacy low-memory tiled fallback for default callers
0b582c301b40c5b1bb2a79eba500e20fe94c75a9 Add FaceDetailer toggle for adaptive tiled encode
a453e26568835c4a9b9e0767dba2a284c990381e Merge pull request #5 from xmarre/codex/facedetailer-force-tiled-path
8589528a08177d06b5f83b29d89910d1af843529 Add FaceDetailer VAE tile size/overlap controls
cd893ebffe49bbdb0d7063546627e8fe548017c1 fix: apply CodeRabbit auto-fixes
bd147892b907a3214f36cd2d04ae6dbd1b4da4da fix: apply CodeRabbit auto-fixes
ad44765f91c158c6a721e0871c8c5f6ad499b0a2 Merge pull request #6 from xmarre/codex/face-detailer-tile-controls
97872bef3da0a8b77ab97b8d3edfedf6ceebdab1 Merge branch 'ltdrdata:Main' into Main
45101dae9f4bf9a0193ddf8a653347c92e515723 Mitigate FaceDetailer CUDA freezes
dd191d135ba6d9f283fecffca48a0c8438e35c37 Merge pull request #7 from xmarre/codex/face-detailer-freeze-cleanup
2bbcb49d8a4883f3dd3811ec2a0d2e7c956f01af Avoid PIL in tensor resize
91d82be2c3f26e41dee91a8ca0cfa4995bb297cf Merge pull request #8 from xmarre/codex/pil-resize-sigfpe-fix
361f4234742fabe8e53d66a0f5993d938254fdda Fix FaceDetailer post-decode paste-back path
1b93f289489d4e7d475a0159ecb1d7379f60d0cc Fix RGBA paste alpha blending
e399b2c54012e07935be24630eb1d00791f13a16 Merge pull request #9 from xmarre/codex/facedetailer-post-decode-freeze-fix
5a6168aa307ce36b13f434eb711045ee37685c63 Guard force inpaint working size
478c6e8eb5569eb6ee54ca4e69f2929fd2de4c17 Merge pull request #10 from xmarre/codex/facedetailer-force-inpaint-size-guard
65bd1ae3e0a48e6d16b3f956c2fabb1fd28a23c6 Fix FaceDetailer resize quality regression
01e1afa642bfbf8b69d1bad9f5b5b3a5756e8404 Add CUDA resize CPU fallback
d319b4d77c2aea80d81491ed349c47e7d4dc2495 Merge pull request #11 from xmarre/codex/facedetailer-quality-shrink-freeze-fix
59a9a829c57ef54253b8b72d32db7dbd73796cdc Revert "[codex] Fix FaceDetailer resize quality regression"
fe6c5815cd3f0f0ebd80a82eae27bd0c5b17022b Merge pull request #12 from xmarre/revert-11-codex/facedetailer-quality-shrink-freeze-fix
e12fc36904c4ceaa97955557869e9da069fdce61 Revert "[codex] Guard force inpaint working size"
f3c3cfeca246309583cca280c62bed72bd848cb5 Merge pull request #13 from xmarre/revert-10-codex/facedetailer-force-inpaint-size-guard
17450075a0b6916f7701284edf15c7a79216e3ae Avoid RGB resize for tiny post-detail shrink
6636fdfe260af9cff4dc616a691fff258c955984 Merge pull request #14 from xmarre/codex/post-detail-shrink-mask-inset
e5a28dc3ae18bac992c0347bd1e35037b412b27e Reduce FaceDetailer frame cleanup churn
e3a6d42d518cc3dea6fd33fd79c3e7c921b92be3 Merge pull request #15 from xmarre/codex/impact-frameloop-cleanup
201913b5668ed45182d49931dee41cf5bc705310 Disable hot path detailer cleanup
54a00c6dad34d6c55e0520219015c0aae339daf3 Merge pull request #16 from xmarre/codex/disable-hot-cleanup-noop
3ccbcdb2471cf541431aea1d49cd7dc08519d019 Move detailer latents to CPU before VAE decode
61a5472aec12bb8c4a5f16ff1666c44b462ec4d5 Merge pull request #17 from xmarre/codex/detailer-predecode-cpu-boundary
61a48b14948d90bb579267128d5e049c54a06209 Guard WSL SAM release before detail segments
d71e74f34dae137d99385ce24d35583812fbb69f Address SAM guard review feedback
5ae9fad526082974ad4e3e67574ef4cd64513c16 Clarify AutoRetry detailer trace prefix
cded2ebbe5aac779e1e56cb38f7ead2fdbde813e Merge pull request #18 from xmarre/codex/impact-sam-presegment-wedge-guard
4d47f2dfbe56455d3dd79a992e714fe79a56591b Guard enhance detail entry blur path
5bd75bb12982d270191dee6ab3c2277738449071 Address enhance detail review comments
bf621ab0270bcbf599d17013b36b891d4764157d Merge pull request #19 from xmarre/codex/enhance-detail-entry-guard
cccdde2a4c811d11244e3811687541d339e55397 Use OpenCV for CPU tensor resize
8796696d2e5ff35945010b29245c19f3fba5088e Handle bfloat16 CPU resize conversion
f1ed0fc751282c992881210d24a441ef3eb66333 Merge pull request #20 from xmarre/codex/cpu-cv2-tensor-resize-20260531
4f7844233454cee4aea07248293cae9e8d14d26d Use OpenCV for WSL mask blur
edf9edb3ede53ee23847a3022512816208d5ac73 Merge pull request #21 from xmarre/codex/wsl-mask-blur-cv2
05ad4b7e9753d183519fbb00f0c9d3c5c0c57b46 Guard detailer paste against non-finite crops
009f7dcb5e7915170edafb1ccfce8f68e211ff01 Merge pull request #22 from xmarre/codex/detailer-nonfinite-paste-guard
f44b24f35c1fc8fbf19dd8e14e2d693db2c3d7de Fix linked wildcard UI feedback
53cdeda4df09f8447b2194a80879bb2ea0163c77 Address wildcard feedback review comments
9f1a812921df2ebc3902d693ed6aad3cef28fdad Merge pull request #23 from xmarre/codex/impact-wildcard-display-fix
7d9db56e2372d266019b2801555c9e334aa4b056 Reduce FaceDetailer zero-detection memory work
526239737a886d1b0d86f03cefc88a1c06e50e3c Merge pull request #24 from xmarre/codex/facedetailer-low-peak-zero-sam
```
