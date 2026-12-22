# Independent Hostile Review — ComfyUI Workflow Persistence & Wildcard Reproduction

**Review date:** 2026-12-22  
**Reviewer:** Antigravity (independent source-level, git-topology, and executable audit)  
**Scope:** Draft PRs [`comfyui_image_metadata_extension#8`](https://github.com/xmarre/comfyui_image_metadata_extension/pull/8) and [`ComfyUI-Impact-Pack#26`](https://github.com/xmarre/ComfyUI-Impact-Pack/pull/26), overlay compatibility with [`ComfyUI-Impact-Pack#25`](https://github.com/xmarre/ComfyUI-Impact-Pack/pull/25), and persistence behavior on `ComfyUI_frontend` `v1.63.0`.  
**Production PRs modified:** None. No PR comments, reviews, subscriptions, or scheduled tasks created.

---

## Executive Verdicts

| Review Target | Verdict | Summary |
|---|---|---|
| **1. `comfyui_image_metadata_extension` PR #8** (`cf39257`) | **Do not merge as-is (targeted P2 fix needed)** | Writer fix (`node.py`) is right and removes the root cause cleanly. However, load-time cleanup (`web/workflow_snapshots.js`) deletes by loose structure alone without ownership verification or strict field-type checks (silent data loss on legitimate extension-owned workflow objects, empty templates, future schemas, and malformed `NaN`/non-numeric values). Also missing `jpg_with_json`/`webp_with_json`/`full` scope tests and migration notes. |
| **2. `ComfyUI-Impact-Pack` PR #26** (`aba9b69`) | **Merge-ready (non-blocking P3 hardening recommended)** | Forward fix (`impact_server.py`) and narrow load-time repair (`js/wildcard-restore.js`) correctly preserve `populated_text`, `mode`, and wildcard reproduction. Minor P3 ordering/guard hardening recommended (`widgets_values` length/list check before mutating `named`, and optional handling of missing `named.mode`). |
| **3. Impact-Pack PR #25 + PR #26 overlay** (`f97ff75` + `aba9b69`) | **Merge-ready / Compatible** | Clean `ort` merge with zero conflicts. `46/46` Python tests and `7/7` Node tests pass. Verified end-to-end with the real PR #25 wildcard engine that legacy PR #25-saved workflows fail SHA-256 provenance matching before PR #26's restore hook, pass afterward, and replay byte-identically with identical provenance after wildcard definitions change. |
| **4. Combined operation with `ComfyUI_frontend` (`v1.63.0`)** | **Source-compatible; live GPU/ComfyUI E2E unqualified** | Zero semantic changes between `v1.62.3` and `v1.63.0` in `extensionPersistence.ts`, `coreSettings.ts`, `useLitegraphSettings.ts`, `draftCacheV2.ts`, `platformWorkflowHandoff.ts`, or `graphSerializer.ts`. Full live ComfyUI server + installed overlay + cross-tab E2E on `v1.63.0` could not run in this CPU-only VM without `torch`. |

---

## 1. Verified Repository Topology & Commit Identifiers

All claims verified directly via `git` and `gh` against GitHub on 2026-12-22:

| Repository | Ref / PR | Verified Commit SHA | Parent / Base | Topology Notes |
|---|---|---|---|---|
| `xmarre/comfyui_image_metadata_extension` | `main` | `7f6d0207bbf751d8e516016ccf7f233a9cca3f8d` | — | `27` ahead / `0` behind `edelvarden/comfyui_image_metadata_extension` `main` (`0fbd59e`). |
| `xmarre/comfyui_image_metadata_extension` | PR #8 (`xmarre/determined-cori-yuupl5`) | `cf392573e7a9223ba46f237acd331195b2c7f5e1` | `7f6d020` (`main`) | Draft, `MERGEABLE` / `CLEAN`, single commit, 6 files (`+146 / -15`). CodeRabbit check `SKIPPED`. |
| `xmarre/comfyui_image_metadata_extension` | `mirror/workflow-sidecar-snapshots-20261222` | `666b1a69673a6f2ec25e7c069266168b96971526` | `99cfa33` → `7f6d020` | Empty tree diff vs PR #8 (`cf39257`). Contains **no** harnesses, benchmarks, or evidence artifacts. |
| `xmarre/comfyui_image_metadata_extension` | PR #3 (`codex/workflow-sidecar-compat`) | `d9357c7b9b945320ff0acc0e21b8d6b105468356` | merged 2026-04-18 | Added `build_workflow_json_payload()` with `payload.setdefault("workflow", workflow)`. |
| `xmarre/ComfyUI-Impact-Pack` | `Main` | `526239737a886d1b0d86f03cefc88a1c06e50e3c` | — | Merge-base with `ltdrdata/ComfyUI-Impact-Pack` `Main` (`cefd6ec`) is `429d0159ad429e64d2b3916e6e7be9c22d025c3c` (`63` ahead / `215` behind). |
| `xmarre/ComfyUI-Impact-Pack` | PR #26 (`xmarre/determined-cori-yuupl5`) | `aba9b6912b5382fdaa368c325632a8b019020b5d` | `5262397` (`Main`) | Draft, `MERGEABLE` / `CLEAN`, single commit, 4 files (`+129 / -0`). CodeRabbit check `SKIPPED`. |
| `xmarre/ComfyUI-Impact-Pack` | `mirror/wildcard-named-values-20261222` | `c91d998054e74e1763b5a184ef9cfa29c590a0e2` | `5262397` (`Main`) | Empty tree diff vs PR #26 (`aba9b69`). Contains **no** harnesses, benchmarks, or evidence artifacts. |
| `xmarre/ComfyUI-Impact-Pack` | PR #25 (`xmarre/bold-clarke-rhhlld`) | `f97ff751fe7ce7b3d444e64ba3fcaaf369b64639` | `5262397` (`Main`) | Draft, `MERGEABLE` / `CLEAN`, 5 commits, 8 files. Merge-base with PR #26 is `5262397`. |
| `ltdrdata/ComfyUI-Impact-Pack` | `Main` | `cefd6ec120317b39b02d7ee441dca09b431014a7` | — | Contains commit `d246db9e2736a7ef0edfca50b521113fc021ea2d` (2026-11-03), which **already updates `widgets_values_named`**. |
| `Comfy-Org/ComfyUI_frontend` | `e7d0d3e691` (#15924) | `e7d0d3e69143993ba4168b6a283fb395beeef64b` | 2026-08-25 | `refactor: harden ECS migration boundaries (#15924)`. |
| `Comfy-Org/ComfyUI_frontend` | `f6a17834ab` (#23246) | `f6a17834abdabad5ae13fc0e8fd5fb2bcc82afaa` | 2026-11-13 | Changed `Comfy.Workflow.NamedValuesRestore` `defaultValue: false` → `true`. |
| `Comfy-Org/ComfyUI_frontend` | `v1.62.3` / `v1.63.0` | `fd07b733` / `f139c90d` | — | `v1.63.0` released 2026-12-21T21:23:24Z. |
| `Comfy-Org/ComfyUI_frontend` | PR #14897 | `1c1a3bf4c5289d7f1a7ee3841156cc454e6a21f6` | `main` | Open, non-draft (`fix: repair workflow draft persistence and history recovery`). |
| `xmarre/ComfyUI-DoRA-Dynamic-LoRA-Loader` | `main` | `0b4e7af` | — | v1.1.0 release. |
| `xmarre/ComfyUI-ScaleLockedResidualDiffusion` | `main` | `adb912b` | — | PR #28 merged. |

**Overlay compatibility:** Both PR #8 and PR #26 remain independently applicable single-commit changes on their respective base branches (`7f6d020` and `5262397`).

**Ground-truth artifact limitation:** `C:\Users\marre\Downloads\ComfyUI_42021_semantic_seed_variance (3).json` (plus `(1)`/`(2)` siblings and the scrubbed derivative) could not be uploaded to this remote Linux VM. All counts/sizes attributed to the original file (`3,550,029 B`, `1,419,727 B` compact, 89 nodes, 117 links, levels 0–10, node 56 widget lengths, node 82 value) are therefore **reported (QFN), not directly inspected here**. Synthetic 89-node/117-link fixtures and a synthetic 3-shape depth-10 chain were used instead.

---

## 2. Independently Established Root Causes

### 2.1 Metadata Extension — Recursive `extensions.workflow` Growth

**Defect classification:** Interoperability failure between an invalid sidecar file-format wrapper and valid unknown-key preservation.

**Verified lifecycle:**
1. **Serialization (`serializeWorkflow`, `graphSerializer.ts:304-347`):** Produces 0.4-schema workflow JSON with `last_node_id`, `last_link_id`, `nodes`, `links`, `version: 0.4`, and `extensions` (when non-empty). Calls `runExtensionSerializeHook` (`extensionPersistence.ts:287-326`), which merges `namespaced` and `legacy` keys into `canonical.extensions` and emits **no** unknown top-level keys in the final serialized document.
2. **Prompt queueing (`executionUtil.ts:77`, `app.ts:1997-2001`):** `extra_pnginfo["workflow"]` holds `graph.serialize()`, which has `extensions.workflow` (snapshot $N-1$) and **no top-level `workflow` key**.
3. **Sidecar construction (`meta_base/modules/nodes/node.py:139-149,436-447`):** `build_workflow_json_payload` creates `payload = dict(workflow)` and runs `payload.setdefault("workflow", workflow)`. Because the serialized graph has **no** top-level `workflow` key, `setdefault` fires on **every** save, attaching a full sibling copy of snapshot $N$ (which itself already carries `extensions.workflow` = snapshot $N-1$).
4. **JSON import (`src/scripts/metadata/json.ts` — identical in April 2026 commit `693b8383d6` and `v1.63.0`):** `getDataFromJSON` passes the raw parsed JSON object directly as `{ workflow: jsonContent }`. The wrapper was never required by `ComfyUI_frontend`.
5. **Unknown-key preservation (`extensionPersistence.ts:271-285`):** `hydrateExtensionPayload` reads `data.extensions` into `namespaced` and unknown top-level keys (including `workflow`, `seed_widgets`, `widget_idx_map`) into `legacyFields`, then executes `for (const key of Object.keys(legacyFields)) delete namespaced[key]`. Top-level `workflow` (snapshot $N$) **replaces** `extensions.workflow` (snapshot $N-1$).
6. **Subsequent serialization (`extensionPersistence.ts:319-323`):** `legacyFields.workflow` (snapshot $N$) is emitted back under `extensions.workflow`, leaving the top-level `workflow` slot empty again so step 3 repeats on the next save.
7. **Why `setdefault` does not cap depth at 1:** On every import/serialize round trip, `extensionPersistence.ts` moves the previous top-level `workflow` key down into `extensions.workflow`, clearing the top-level key so `setdefault("workflow", workflow)` succeeds again with the newer snapshot.

**Competing explanations independently ruled out:**
- **`platformWorkflowHandoff.ts`:** Confirmed unrelated. `workflow: unknown` (`:20`) is only the outgoing `postMessage` envelope payload (`:64-67`). `withoutLongNamedCopies` (`:102-117`) deletes `widgets_values_named` on `Note`/`MarkdownNote` nodes with strings `> 1024` chars in a cloned copy (`JSON.parse(JSON.stringify(open.activeState))`, `:124-126`). It never writes to graph persistence.
- **DoRA State Manager:** Confirmed unrelated to recursive `extensions.workflow` growth (verified no writes to root `workflow` key in `dora/web/`).

**Complexity adjudication:**
- For a chain of $k$ approximately constant-sized snapshots of size $s$:
  - **File size per round:** $\Theta(k \cdot s)$ — **linear** in round-trip count (verified in 20-round simulation: constant deltas `408–410 B/round` on synthetic fixture; QFN's reported deltas `120–149 KB/level` across 11 levels).
  - **Cumulative bytes serialized across $k$ round trips:** $\Theta(k^2 \cdot s)$ — **quadratic**.
  - **Equal-workload amplification:** Comparing $\sum_{i=0}^{10} s_i$ against a single clean serialization $s_0$ compares 11 events to 1 event; for an equal 11-event baseline, amplification is $\sim 5.0\times$–$6.0\times$ (mean snapshot depth $(k+2)/2$), not $53\times$.
  - **CPU/memory:** Measured separately below (Section 7); `extensionPersistence.ts` performs multiple `structuredClone` passes per serialize/hydrate in addition to `JSON.stringify`/`JSON.parse`.

**Sidecar format compatibility:**
- `png_with_json`, `jpg_with_json`, and `webp_with_json` all share the single sidecar writer (`node.py:436-447`).
- Embedded PNG `workflow` tEXt chunks (`prepare_pnginfo`, `node.py:481-490`) **never** used `build_workflow_json_payload`; JPEG/WebP EXIF stores only A1111 `parameters`, not `workflow`.
- No consumer in `meta`, `impact`, `dora`, `slrd`, or `ComfyUI_frontend` reads `sidecar["workflow"]`. Removing the wrapper is a justified format fix; external third-party scripts (if any) relying on `sidecar["workflow"]` must read the JSON root.

### 2.2 Impact-Pack — `widgets_values_named` vs `widgets_values` Divergence

**Verified root cause:**
- `ComfyUI_frontend` `src/platform/settings/constants/coreSettings.ts:179-184` sets `Comfy.Workflow.NamedValuesRestore` to `defaultValue: true` (changed by `f6a17834ab` / PR #23246 on 2026-11-13; still marked `experimental: true` in `v1.63.0`).
- `LGraphNode.ts:358-373` (`serializeWidgetValues`) builds both `widgets_values` and `widgets_values_named` from the same live widget values during `graph.serialize()`.
- `widgetValueStore.ts:202-230` (`getRestoredWidgetValue`) restores from `named[widget.name]` whenever `LiteGraph.namedValuesRestore` is `true` and the key is an own property of `named`.
- In `xmarre/ComfyUI-Impact-Pack` `Main` (`5262397`), `modules/impact/impact_server.py:601-609` (`onprompt_populate_wildcards`) mutates `extra_data.extra_pnginfo.workflow.nodes[*].widgets_values[1]` and `[2]` **only**, leaving `widgets_values_named` holding the pre-run `populated_text` (often unexpanded wildcard tokens) and `mode: "populate"`.
- **Functional impact verified:** Reloading the saved image/workflow restores the stale `populated_text` and `populate` mode. On the next run, `onprompt_populate_wildcards` re-expands `wildcard_text` against the current wildcard definitions. In our audit, when the wildcard definition changed from `standing_21` to `sitting_21`, `impact_base` and `impact_pr25` both produced `sitting_21` instead of `standing_21` (`reproduced_exact: false`).

**Supported wildcard modes (verified from `impact_pack.py:3166-3170,3202-3205`):**
- `populate`, `fixed`, `reproduce` (no `auto` mode exists). Legacy boolean `true` maps to `"populate"`, `false` to `"fixed"` (`impact_server.py:550-556`).
- `ImpactWildcardProcessor.doit` and `ImpactWildcardEncode.doit` always process `kwargs['populated_text']` at execution time using `kwargs['seed']`.
- In `queueSubmission.ts:509-524,880-885`, `beforeQueued` runs before `graphToPrompt()` and `afterQueued` runs after submission; therefore `prompt`, `widgets_values`, and `widgets_values_named` capture the same seed value for a given queue item.

---

## 3. Ranked Findings

### [P2] Loose structural predicate without ownership verification can silently delete legitimate extension data
- **Target:** `comfyui_image_metadata_extension` PR #8 — [`web/workflow_snapshots.js:6-20`](file:///home/antigravity/review_work/meta_pr8/web/workflow_snapshots.js#L6-L20)
- **Origin:** Introduced by PR #8 (inherent ambiguity from pre-existing PR #3 format).
- **Violated invariant:** A migration owned by one extension must not silently destroy unrelated extensions' persisted data.
- **Triggering conditions & reproduced evidence (`hostile_meta_audit.mjs`):**
  - `extensions.workflow` holds a legitimate complete 0.4 workflow (e.g., comparison baseline, embedded template, provenance snapshot): **deleted (`stillHasExtWorkflow: false`)**.
  - `extensions.workflow` holds an empty template `{ last_node_id: 0, last_link_id: 0, nodes: [], links: [], version: 0.4 }`: **deleted**.
  - `extensions.workflow` holds a workflow object with extra custom fields (`custom_provenance_marker`): **deleted**.
  - `extensions.workflow` holds malformed/future data `{ last_node_id: "oops", last_link_id: null, nodes: [], links: [], version: NaN }` or `version: 99`: **deleted**.
  - Prototype-inherited `last_node_id`/`last_link_id` pass the `in` operator check.
  - Mixed legacy sidecar `graphData.workflow` + legitimate workflow `graphData.extensions.workflow`: **both deleted** (whereas non-workflow `extensions.workflow` survives cleanly).
- **Root limitation:** Because PR #3 wrote `setdefault("workflow", workflow)` with no ownership marker, an arbitrary complete 0.4 workflow stored at `extensions.workflow` is intrinsically ambiguous with an obsolete sidecar snapshot.
- **Smallest correct fix:**
  1. Tighten `isSerializedWorkflow` to validate plain objects, `Object.hasOwn`, `Number.isFinite(value.version) && value.version === 0.4`, `typeof value.last_node_id === "number"`, and `typeof value.last_link_id === "number"` (plus optional `id` check where appropriate).
  2. For `graphData.workflow` (top-level), verify strong wrapper evidence (e.g., matching root `id` when both present, or matching `last_node_id`/`last_link_id`).
  3. For `graphData.extensions.workflow`, decide explicitly between: (a) conservative ownership heuristic (require matching root `id` when both root and snapshot carry UUID `id`s, which protects third-party baselines/templates with distinct IDs while still stripping all UUID-era chains from the same workflow), or (b) user-visible notification/toast when stripping ambiguous snapshots. Note: older pre-UUID snapshots without `id` remain a tradeoff to document in release notes.

### [P2] Pre-contaminated workflows remain unnormalized on open tabs, Save/Save As, autosave, PNG metadata, and direct backend writes
- **Target:** `comfyui_image_metadata_extension` PR #8 — [`modules/nodes/node.py:436-447`](file:///home/antigravity/review_work/meta_pr8/modules/nodes/node.py#L436-L447), [`web/index.js:1-7`](file:///home/antigravity/review_work/meta_pr8/web/index.js#L1-L7)
- **Origin:** Architectural boundary choice of PR #8 (prevention of new growth on backend; cleanup only on frontend `beforeConfigureGraph`).
- **Violated invariant / gap:** Users expecting updating PR #8 alone to halt inflated PNGs/sidecars/drafts from an already-open tab will continue persisting the full existing `extensions.workflow` chain until they reload/reimport.
- **Verified evidence (`hostile_python_audit.py`, `hostile_meta_audit.mjs`):**
  - Passing a depth-2 contaminated workflow into `meta_pr8` `save_images(..., output_format="png_with_json")` leaves `extensions.workflow` intact in **both** the JSON sidecar (`sidecar_keeps_ext_workflow: true`) and the PNG `workflow` tEXt chunk (`png_keeps_ext_workflow: true`), while removing only the top-level `workflow` wrapper.
  - Simulating Save on an open tab holding a depth-2 chain without reloading emits `open_tab_save_without_reload_depth: 2`.
  - Normal startup draft restoration (`useWorkflowPersistenceV2.ts:426`) and undo/redo (`changeTracker.ts:731`) go through `app.loadGraphData`, which invokes `beforeConfigureGraph`; direct `graph.configure` (`restoreContentsBeforeReload`, `app.ts:1535`) bypasses it. `app.ts:1585` (`clone(graphData)`) insulates `loadGraphData` callers from PR #8's in-place mutation.
- **Smallest correct fix:** Do **not** silently add unguarded recursive stripping in `node.py` (which would compound the P2 ownership ambiguity above). Instead, state clearly in PR/release notes that PR #8 prevents *new* nesting and cleans *on load/reload*, so open tabs must be reloaded/reimported (and API callers submitting pre-contaminated workflows retain them until cleaned).

### [P3] `onprompt_populate_wildcards` mutates `widgets_values_named` before validating `widgets_values` list/length
- **Target:** `ComfyUI-Impact-Pack` PR #26 — [`modules/impact/impact_server.py:605-614`](file:///home/antigravity/review_work/impact_pr26/modules/impact/impact_server.py#L605-L614)
- **Origin:** Ordering introduced by PR #26 (indexing assumption pre-existing).
- **Triggering conditions & reproduced evidence (`hostile_python_audit.py`):**
  - `widgets_values: []` or `["__pos__", "old"]`: mutates `widgets_values_named` to `["standing_21", "reproduce"]`, then raises `IndexError` on `widgets_values[1]`/`[2]` (swallowed and logged by `onprompt` line 653), leaving `named` updated and `positional` unchanged/partially mutated.
  - `widgets_values: {"populated_text": "old", "mode": "populate"}`: sets dict integer keys `1` and `2` on `widgets_values` without raising.
  - Missing `widgets_values` with `widgets_values_named` present: skips updating `named`.
  - Normal ComfyUI-serialized `ImpactWildcardProcessor`/`Encode` nodes always serialize a length >= 4 list, so this does not trigger in standard workflows.
- **Smallest correct fix:** Guard with `if isinstance(widgets_values, list) and len(widgets_values) >= 3:` before mutating both `named` and `widgets_values` (or handle `named`-only dicts independently). Optionally verify `node.get("type") in ("ImpactWildcardProcessor", "ImpactWildcardEncode")`.

### [P3] `js/wildcard-restore.js` edge cases (partial `named`, positional assumptions, legacy bool)
- **Target:** `ComfyUI-Impact-Pack` PR #26 — [`js/wildcard-restore.js:8-19`](file:///home/antigravity/review_work/impact_pr26/js/wildcard-restore.js#L8-L19)
- **Observed behavior (`hostile_impact_audit.mjs`):**
  - If `widgets_values_named` omits `mode` (`{ wildcard_text, populated_text: "__a__", seed: 42 }`) while `widgets_values` is `["__a__", "expanded", "reproduce", 42]`, `named?.mode === "populate"` is `false`, so stale `populated_text` is kept.
  - Positional slot indices `1` (`populated_text`) and `2` (`mode`) are hardcoded. Verified in git history that both `ImpactWildcardProcessor` and `ImpactWildcardEncode` have kept `[wildcard_text, populated_text, mode]` at indices `0, 1, 2` since `af1ef7e` (2025-01-27).
  - Legacy boolean `mode: true` is not matched.
  - Subgraph nodes (`definitions.subgraphs[*].nodes`) are untouched by both `onprompt_populate_wildcards` and `restoreQueuedWildcardValues` (pre-existing limitation, documented in PR #26).
- **Assessment:** Narrow scoping (`named?.mode === "populate" && mode === "reproduce"`) is the **right** design: `LGraphNode.ts:358-373` ensures the frontend itself cannot produce this combination, avoiding unintended overwrites of `fixed`/`reproduce` user edits.

### [P3] Metadata extension PR #8 missing format coverage in tests and sidecar migration notes
- **Target:** `comfyui_image_metadata_extension` PR #8 — `tests/test_workflow_sidecar.py`, `README.md`
- **Details:** `test_workflow_sidecar.py` tests only `png_with_json` + `metadata_scope="workflow_only"`. Add `jpg_with_json` (the format used by node 70), `webp_with_json`, and `metadata_scope="full"`, plus a test for non-wrapper top-level `workflow` preservation. Document the breaking change (`sidecar["workflow"]` removed) and open-tab reload requirement in `README.md`/release notes.

### [P3] Cross-repo upstream divergence in `xmarre/ComfyUI-Impact-Pack`
- **Details:** `xmarre/ComfyUI-Impact-Pack` `Main` (`5262397`) is `63` ahead / `215` behind `ltdrdata/ComfyUI-Impact-Pack` `Main` (`cefd6ec`). Upstream already fixed the forward writer in `d246db9` (2026-11-03), though without `isinstance(named, dict)` (vulnerable to `AttributeError` if `widgets_values_named` is `None`) and without a load-time restore hook. Reconcile on future upstream rebase.

---

## 4. Migration Safety & Named-Widget Ownership Matrix

### 4.1 `meta` PR #8 `removeSidecarWorkflowCopies` (`hostile_meta_audit.mjs`)

| Test Case | Retained / Deleted | Expected? |
|---|---|---|
| Sidecar copy at top-level `workflow` | Deleted | Yes |
| Nested depth-10 chain with all 3 QFN historical shapes (`seed_widgets` no `extensions`, `widget_idx_map` top+ext, folded `extensions`) | Chain deleted; `seed_widgets` & `widget_idx_map` preserved | Yes |
| Non-workflow values under `workflow` (`"name"`, `null`, `{ id: 1 }`, `{ nodes: [], edges: [] }`, missing `links`) | Retained | Yes |
| Schema v1 (`version: 1`, `state.lastNodeId`, no `links`) | Retained | Yes |
| `workflow` inside node `properties`, `extra`, `extensions.history` | Retained | Yes |
| Subgraph `definitions.subgraphs[*].extensions.workflow` | Retained | Yes |
| Mixed top-level sidecar + non-workflow `extensions.workflow` | Top-level deleted; `extensions.workflow` retained | Yes |
| **Legitimate extension-owned complete 0.4 workflow at `extensions.workflow`** | **Deleted** | **No (P2)** |
| **Empty template workflow at `extensions.workflow`** | **Deleted** | **No (P2)** |
| **Unknown custom field attached to valid historical workflow** | **Deleted** | **No (P2)** |
| **Malformed `version: NaN`, string/null `last_node_id`/`last_link_id`, or `version: 99`** | **Deleted** | **No (P2)** |
| **Prototype-inherited `last_node_id`/`last_link_id`** | **Deleted** | **No (P2)** |
| **Pre-contaminated input passed directly to `node.py` `save_images`** | **`extensions.workflow` kept in PNG & sidecar** | Documented gap (P2) |

### 4.2 Impact-Pack PR #26 `restoreQueuedWildcardValues` (`hostile_impact_audit.mjs`)

| Test Case | Result | Safe? |
|---|---|---|
| Historical `ImpactWildcardProcessor` / `ImpactWildcardEncode` (`named.mode="populate"`, `pos[2]="reproduce"`) | Repaired to `pos[1]` & `"reproduce"` | Yes |
| Both `named.mode="reproduce"` and `pos[2]="reproduce"` (user edit) | Kept `named` | Yes |
| `named.mode="fixed"` and `pos[2]="reproduce"` | Kept `named` | Yes |
| Both `named` and `pos` contain `"populate"` | Kept `named` | Yes |
| Both contain wildcard tokens, `named.mode="populate"`, `pos[2]="reproduce"` | Repaired to `pos[1]` (`__b__`) & `"reproduce"` | Yes |
| Empty string `pos[1]=""`, `pos[2]="reproduce"`, `named.mode="populate"` | Repaired to `""` & `"reproduce"` | Yes |
| `Comfy.Workflow.NamedValuesRestore = false` | Uses positional regardless | Yes |
| Non-string `pos[1]` (`12345`) or dict-shaped `widgets_values` | Ignored without throw | Yes |
| Missing `named.mode` with stale `named.populated_text` | Not repaired (stale kept) | Minor gap (P3) |
| Legacy boolean `pos[2]=true` | Not matched | Minor gap (P3) |
| Reordered positional widgets | Would copy wrong slot into `named.populated_text` | Latent only (order unchanged since 2025-01-27) |

---

## 5. Test Coverage & Exact Results

| Suite | Revision | Command / Note | Result |
|---|---|---|---|
| `meta_pr8` Node tests | `cf39257` | `node --test tests/*.test.mjs` | **5 passed, 0 failed** |
| `meta_pr8` Python test | `cf39257` | `python -m pytest -q --rootdir=tests --confcutdir=tests tests` | **1 passed, 0 failed** |
| `meta_base` + PR #8 Python test | `7f6d020` | Same test redirected to `meta_base` | **1 failed** (confirms regression fails unfixed) |
| `meta_pr8` bare `pytest -q` | `cf39257` | Without `--rootdir`/`--confcutdir` | **ERROR at setup** (`meta_pr8/__init__.py` relative import) |
| `impact_pr26` Node tests | `aba9b69` | `node --test tests/test_wildcard_restore.mjs` | **3 passed, 0 failed** |
| `impact_pr26` Python tests | `aba9b69` | `python -m pytest -q --rootdir=tests --confcutdir=tests tests/test_wildcard_saved_values.py` | **3 passed, 0 failed** |
| `impact_base` + PR #26 Python test | `5262397` | Same test redirected to `impact_base` | **2 failed, 1 passed** (confirms regression fails unfixed) |
| `impact_pr25` Python tests | `f97ff75` | `test_wildcard_provenance.py` | **43 passed, 0 failed** |
| `impact_merged` (PR #25 + PR #26) Python | merged | `test_wildcard_saved_values.py` + `test_wildcard_provenance.py` | **46 passed, 0 failed** |
| `impact_merged` (PR #25 + PR #26) Node | merged | `test_wildcard_restore.mjs` + `test_wildcard_feedback.mjs` | **7 passed, 0 failed** |
| PR #25 saved artifact → PR #26 restore → real `wildcards.py` replay (after wildcard dict changed) | `f97ff75` → `aba9b69` | Custom script with real `wildcards.py` | **SHA match: `False` before → `True` after; byte-identical replay & provenance; `fixed` edit drops provenance** |
| `impact_pr26` bare `pytest -q --collect-only` | `aba9b69` | Without `--rootdir`/`--confcutdir` | **3 collection errors** (`ModuleNotFoundError: folder_paths`) |
| `dora/tests/test_impact_wildcard_contract.py` | `impact_base` / `impact_pr26` | `IMPACT_PACK_SOURCE=...` | **2 failed, 3 passed** (`NameError: resolve_wildcard_text_input`, identical on both) |
| `dora/tests/test_impact_wildcard_contract.py` | `impact_pr25` / `impact_merged` | `IMPACT_PACK_SOURCE=...` | **5 failed** (PR #25 changes `doit` to 2-tuple & `send_sync` arity, identical on both) |
| Hostile audit scripts | `meta_base`/`pr8`, `impact_base`/`pr26`/`pr25`/`merged` | `hostile_meta_audit.mjs`, `hostile_impact_audit.mjs`, `hostile_python_audit.py` | Completed; all evidence above captured directly |

---

## 6. Performance, Storage & Frontend PR #14897 Adjudication

**Audit of Claude's 20-round figures:**
- Reported: sidecar `6,883,246 B` → `163,874 B` (`97.6%`), browser draft `3.71 MB` → `0.19 MB` (`94.9%`), load median `~1600 ms` → `~800 ms` (`2×`), serialize median `~170–200 ms` → `~10–15 ms` (`11.3–20×`).
- **Missing methodology details:** Claude did not disclose sample count, variance/p95, hardware specs, or separate `graph.serialize()` from `JSON.stringify()` / `structuredClone()`. It is also unstated whether `3.71 MB` is UTF-8/string length or UTF-16 budget bytes.
- **Draft storage representation verified in `ComfyUI_frontend` `v1.63.0`:**
  - `draftPayloadStore.ts`, `workflowDraftStoreV2.ts`, `comfyWorkflow.ts` (`save`/`saveAs`), and `workflowStore.ts` all serialize drafts with **compact `JSON.stringify(...)` (no indentation)**.
  - QFN's 2-space indentation multiplier (`3,550,029 / 1,419,727 = 2.50×`, i.e., `+150%`) comes from the **Export** path (`workflowActionsService.ts:77`, `JSON.stringify(workflow, null, 2)`), **not** IndexedDB drafts.
  - However, `draftPayloadStore.ts:56,105-107,516` enforces `DRAFT_PAYLOAD_BUDGET_BYTES = 64 * 1024 * 1024` using `estimateBytes(payload) = (payload.data.length + 160) * 2` (**UTF-16 2× multiplier**) and broadcasts payloads over `BroadcastChannel('comfy-workflow-drafts')`.
- **Independent Headless Chromium 159 / V8 benchmark (synthetic 89-node, 117-link workflow, 15 iterations after 3 warmups):**

| Metric | Clean (189.7 KB) | Depth-20 chain (3.98 MB) | Unfixed sidecar (7.96 MB) | Ratio (depth-20 / clean) |
|---|---:|---:|---:|---:|
| Compact JSON size | 189,708 B | 3,981,566 B | 7,963,144 B | `21.0×` (`42.0×` sidecar) |
| `draftPayloadStore` UTF-16 budget (`(len+160)*2`) | 379,736 B (0.6% of 64 MB) | 7,963,452 B (12.4% of 64 MB) | — | `21.0×` |
| `JSON.stringify` median / p95 | `2.4 ms` / `2.7 ms` | `14.8 ms` / `46.9 ms` | — | `6.2×` / `17.4×` |
| `JSON.parse` median / p95 | `0.3 ms` / `0.4 ms` | `6.4 ms` / `47.5 ms` | `12.2 ms` / `103.0 ms` | `21.3×` / `118.8×` (`40.7×` sidecar) |
| `structuredClone` median / p95 | `2.6 ms` / `3.3 ms` | `23.7 ms` / `66.5 ms` | — | `9.1×` / `20.2×` |

- **Explanation of Claude's `170–200 ms` serialize timing:** Plausible on real workloads because `extensionPersistence.ts:282,302-304,322,334-335` executes multiple `structuredClone` passes per serialize/hydrate alongside `JSON.stringify` and GC. Our measurements confirm real CPU/latency and cross-tab clone pressure (only ~8 tabs of a depth-20 draft exhaust the 64 MB UTF-16 cap!).
- **Indentation overhead note:** On our synthetic flat 89-node fixture, 2-space pretty-printing added `77.1%` (`2.08 MB → 3.69 MB`), whereas QFN observed `150%` on the real deeply nested workflow.
- **Relation to frontend PR #14897 (`1c1a3bf4`):** Complementary, not overlapping. PR #8 eliminates artificial 21× draft inflation (reducing frequency of quota exhaustion); PR #14897 remains necessary for legitimate quota exhaustion, cross-tab index races, and orphan collection.

---

## 7. Adjacent Subsystem Audit

| Subsystem | Status | Verified Evidence |
|---|---|---|
| **DoRA State Manager** (`0b4e7af`) | No PR needed; latent helper footgun noted | Every caller of `setQueuedInput` (`dora_state_manager.js:5125,5182,5193,5194,5340,5372,5374,5375,5395,5426`) explicitly passes `syncWidget: false`. `syncQueuedWorkflowWidget` (`:5099`) is only invoked when `syncWidget` is truthy. `mutatePromptForStateSeedNode` (`:5543-5547`), `recoverLegacyQueuedStateSeed` (`:5616-5629`), serialize sync (`:5856-5874`), and `dora_state_manager_distribution_safe.js:45-50` handle both `widgets_values` and `widgets_values_named`. **Latent footgun:** `setQueuedInput` still defaults `syncWidget = true` (`:5108`), and `syncQueuedWorkflowWidget` (`:5099-5106`) plus `syncNodeWidgetsValueCache` (`:2830-2836`) only update `widgets_values`. |
| **`Krea2SemanticTextEncode` (SLRD `adb912b`)** | No write-back defect found | `slrd/semantic_nodes.py` contains no `PromptServer`/`send_sync` calls; `slrd/js/krea2_semantic_widgets.js` only disables controls on `Krea2TokenGuidance`. QFN's historical level-1 1754-char `text` value (matching in both representations) cannot be attributed to a widget write-back in this repo. |
| **`rgthree/rgthree-comfy`** | **Confirmed defect** | `src_web/comfyui/seed.ts:224` (`handleApiHijacking`) writes `workflowNode.widgets_values![seedWidgetndex] = seedToUse;` without updating `widgets_values_named`. |
| **`yolain/ComfyUI-Easy-Use`** | **Confirmed defect** | `py/server.py:140-156` (`workflow_seed_update`) mutates `node['widgets_values'][widget_idx] = seed` (and `easy globalSeed` indices `0`/`length-1`) without updating `widgets_values_named`. Also reads `workflow['seed_widgets']` at top level (`:68`), which `extensionPersistence.ts` folds into `extensions.seed_widgets`. |
| **Upstream `ComfyUI_frontend` API** | Recommended | Four packs (Impact-Pack, DoRA's latent helper, rgthree, Easy-Use) independently hand-roll positional writes to `workflowNode.widgets_values[index]`. An upstream-compatible helper to update saved workflow widget values across both positional and named maps (or documenting the invariant prominently for `Comfy.Workflow.NamedValuesRestore`) is warranted. |

---

## 8. Rejected Hypotheses, False Positives & Unverified Claims

- **Rejected:** `platformWorkflowHandoff.ts` causes `extensions.workflow` recursion (disproven: outgoing envelope + deletes long Note `widgets_values_named`).
- **Rejected:** "Superlinear file-size growth" (disproven: linear file size, quadratic cumulative serialized bytes).
- **Rejected:** PR #26 breaks DoRA's `test_impact_wildcard_contract.py` (disproven: failures are identical with/without PR #26 and stem from pre-existing `resolve_wildcard_text_input` omission and PR #25 return-arity change).
- **Rejected:** 2-space indentation inflates IndexedDB browser drafts (disproven: `draftPayloadStore.ts` stores compact JSON; the 2× budget multiplier is UTF-16 byte estimation, not indentation).
- **Remaining verification limitations:**
  - Original 3.55 MB workflow JSON (`(1)`/`(2)`/`(3)`) and scrubbed copy were unavailable in this VM.
  - Full live ComfyUI backend + PyTorch + Chromium E2E on `v1.63.0` with installed DoRA/Krea2 nodes and frontend overlays was not executed.
  - Cross-tab recovery, memory heap profiling (RSS/JS heap), and dynamic-widget insertion/removal under live LiteGraph were not executed.

---

## 9. Evaluation of Claude's Handoff Quality

| Aspect | Assessment |
|---|---|
| **Accurate & confirmed** | Root causes of both defects; `platformWorkflowHandoff.ts` ruling-out; `e7d0d3e691` and `f6a17834ab` attribution; linear-size / quadratic-work correction; `setdefault` refresh cycle; DoRA `syncWidget: false` + `recoverLegacyQueuedStateSeed`; `Krea2SemanticTextEncode` negative finding; PR topology/draft/CI status; PR #25+#26 clean merge and 46 passing tests; `meta_pr8` bare `pytest` setup error. |
| **Contradicted by evidence** | (1) *"The original Impact Pack (ltdrdata) still has the wildcard bug."* — **False for the forward writer:** upstream `d246db9` (2026-11-03) already updates `widgets_values_named` (lacks `isinstance(..., dict)` guard and load-time restore hook). (2) *"That's the same collection problem as before (root `__init__.py`), and it's identical with either pack"* for DoRA's contract test — **Inaccurate:** it collects cleanly under `--rootdir`/`--confcutdir` and fails at runtime (`NameError: resolve_wildcard_text_input` on base/PR #26; 5/5 assertion/arity failures on PR #25/merged). |
| **Overstated / ambiguous** | (1) *"No data loss"* overstates safety because `isSerializedWorkflow` deletes legitimate extension-owned workflow objects by structure alone. (2) *"On load, the pack removes..."* obscures that open tabs, Save/Save As, autosave, and `node.py` PNG/sidecar writes of pre-contaminated inputs remain unnormalized until reload. (3) Performance table lacks sample counts, p95/variance, hardware, and whether draft size is UTF-8 vs UTF-16 budget bytes. (4) Both mirror branches (`666b1a6`, `c91d998`) contain zero harness or evidence artifacts. |
| **Minor precision note** | Claude wrote *"every `syncQueuedWorkflowWidget` caller passes `syncWidget: false`"* — technically callers pass `syncWidget: false` to `setQueuedInput`, which is the sole caller of `syncQueuedWorkflowWidget`. |

---

## 10. Minimal Recommended Corrections

1. **`comfyui_image_metadata_extension` PR #8:**
   - Tighten `isSerializedWorkflow` (`Object.hasOwn`, plain object, `Number.isFinite(v.version) && v.version === 0.4`, numeric `last_node_id`/`last_link_id`).
   - Reduce false-positive deletions in `extensions.workflow` (e.g., match root `id` when both carry UUID `id`s, or surface a warning/opt-in cleanup for ambiguous snapshots) and document the pre-UUID tradeoff and open-tab reload requirement.
   - Expand `tests/test_workflow_sidecar.py` to cover `jpg_with_json`, `webp_with_json`, and `metadata_scope="full"`, plus non-wrapper top-level `workflow` preservation.
   - Add migration note to `README.md`/release notes that `sidecar["workflow"]` is removed.
2. **`ComfyUI-Impact-Pack` PR #26:**
   - In `modules/impact/impact_server.py:605-614`, check `isinstance(widgets_values, list) and len(widgets_values) >= 3` before mutating `named` and `widgets_values` (optional: also check `node.get("type")`).
   - Optional: add test coverage for truncated/non-list `widgets_values`, `named=None`, and PR #25+#26 replay.
3. **Outside PR scope (separate follow-ups):**
   - Report/fix positional-only `widgets_values` writers in `rgthree/rgthree-comfy` (`seed.ts:224`) and `yolain/ComfyUI-Easy-Use` (`py/server.py:140-156`, plus `extensions.seed_widgets` lookup at `:68`).
   - Flip `setQueuedInput`'s default `syncWidget` to `false` (or update `widgets_values_named`) in DoRA as hardening.
   - Consider updating DoRA's `test_impact_wildcard_contract.py` to compile `resolve_wildcard_text_input` and handle PR #25's 2-tuple return when targeting PR #25.
   - Consider proposing a shared queue-time workflow widget update helper upstream in `ComfyUI_frontend`.
