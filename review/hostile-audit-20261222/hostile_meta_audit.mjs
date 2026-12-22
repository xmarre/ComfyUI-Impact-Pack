import assert from "node:assert/strict";
import { removeSidecarWorkflowCopies } from "/home/antigravity/review_work/meta_pr8/web/workflow_snapshots.js";

const makeWf = (fields = {}) => ({
  id: "11111111-1111-4111-8111-111111111111",
  last_node_id: 296,
  last_link_id: 400,
  nodes: [{ id: 1, type: "KSampler" }],
  links: [[1, 1, 0, 2, 0, "MODEL"]],
  version: 0.4,
  ...fields,
});

const cases = [
  // 1. Legitimate extension-owned complete workflow
  {
    name: "legit_ext_complete_workflow_deleted",
    input: makeWf({ extensions: { workflow: makeWf({ id: "template-compare-uuid", extra: { note: "baseline" } }) } }),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 2. Empty template workflow under extensions.workflow
  {
    name: "empty_template_workflow_deleted",
    input: makeWf({ extensions: { workflow: { last_node_id: 0, last_link_id: 0, nodes: [], links: [], version: 0.4 } } }),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 3. Malformed types passing structural predicate (NaN version, string last_node_id, null last_link_id, non-array? no)
  {
    name: "malformed_version_NaN_deleted",
    input: makeWf({ extensions: { workflow: { last_node_id: "oops", last_link_id: null, nodes: [], links: [], version: Number.NaN } } }),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 4. Future schema version number (e.g. version: 99)
  {
    name: "future_schema_v99_deleted",
    input: makeWf({ extensions: { workflow: { last_node_id: 1, last_link_id: 0, nodes: [123], links: [], version: 99 } } }),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 5. Schema v1 (GRAPH_SCHEMA_VERSION = 1) with state.lastNodeId and no links
  {
    name: "schema_v1_retained",
    input: makeWf({ extensions: { workflow: { id: "x", revision: 0, version: 1, state: { lastNodeId: 1, lastLinkId: 0 }, nodes: [] } } }),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 6. Workflow missing links (older/sparse graph or v1)
  {
    name: "missing_links_retained",
    input: makeWf({ extensions: { workflow: { last_node_id: 1, last_link_id: 0, nodes: [], version: 0.4 } } }),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 7. Prototype-inherited last_node_id (defensive check)
  {
    name: "proto_inherited_last_node_id",
    input: (() => {
      const proto = { last_node_id: 0, last_link_id: 0 };
      const obj = Object.create(proto);
      obj.nodes = [];
      obj.links = [];
      obj.version = 0.4;
      return makeWf({ extensions: { workflow: obj } });
    })(),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 8. Subgraph extensions.workflow (nested subgraph)
  {
    name: "subgraph_extensions_workflow_retained",
    input: makeWf({ definitions: { subgraphs: [{ id: "sg-1", extensions: { workflow: makeWf() } }] } }),
    check: (out) => ({ stillHasSgExtWorkflow: "workflow" in (out.definitions.subgraphs[0].extensions ?? {}) }),
  },
  // 9. Mixed legacy top-level workflow (sidecar copy) + legitimate non-workflow extensions.workflow
  {
    name: "mixed_top_sidecar_and_ext_non_workflow",
    input: makeWf({ workflow: makeWf(), extensions: { workflow: { owner: "third_party", tag: "keep-me" } } }),
    check: (out) => ({ hasTop: "workflow" in out, hasExt: "workflow" in (out.extensions ?? {}), extVal: out.extensions?.workflow }),
  },
  // 10. Mixed legacy top-level workflow (sidecar copy) + legitimate workflow extensions.workflow
  {
    name: "mixed_top_sidecar_and_ext_workflow",
    input: makeWf({ workflow: makeWf(), extensions: { workflow: makeWf({ id: "third-party-diff" }) } }),
    check: (out) => ({ hasTop: "workflow" in out, hasExt: "workflow" in (out.extensions ?? {}) }),
  },
  // 11. Mixed legacy/modern QFN payload shapes (depth-10 chain with all 3 historical shapes)
  {
    name: "qfn_three_shapes_chain_depth_10",
    input: (() => {
      let cur = makeWf({ seed_widgets: { "10": 0 } }); // level 10: no extensions
      for (let lvl = 9; lvl >= 1; lvl--) {
        cur = makeWf({
          last_node_id: 285 + (10 - lvl),
          widget_idx_map: { "10": { seed: 0 } },
          extensions: { widget_idx_map: { "10": { seed: 0 } }, workflow: cur },
        });
      }
      return makeWf({
        last_node_id: 296,
        extensions: { workflow: cur, seed_widgets: { "10": 0 }, widget_idx_map: { "10": { seed: 0 } } },
      });
    })(),
    check: (out) => ({
      hasTop: "workflow" in out,
      hasExtWorkflow: "workflow" in (out.extensions ?? {}),
      keptSeedWidgets: !!out.extensions?.seed_widgets,
      keptWidgetIdxMap: !!out.extensions?.widget_idx_map,
    }),
  },
  // 12. Unknown custom field attached to otherwise valid historical workflow object
  {
    name: "unknown_field_on_historical_workflow_deleted",
    input: makeWf({ extensions: { workflow: makeWf({ custom_provenance_marker: "important" }) } }),
    check: (out) => ({ stillHasExtWorkflow: "workflow" in (out.extensions ?? {}) }),
  },
  // 13. Caller mutation check
  {
    name: "mutates_input_in_place",
    input: makeWf({ extensions: { workflow: makeWf() } }),
    check: (out, origRef) => ({ sameRef: out === origRef, deletedOnOrig: !("workflow" in origRef.extensions) }),
  },
];

for (const c of cases) {
  const ref = c.input;
  removeSidecarWorkflowCopies(ref);
  console.log(JSON.stringify({ case: c.name, result: c.check(ref, ref) }));
}
// 14. Double-check non-object extensions value & array extensions
for (const badExt of [null, undefined, 42, "str", [], { workflow: null }, { workflow: [] }]) {
  const wf = makeWf({ extensions: badExt });
  assert.doesNotThrow(() => removeSidecarWorkflowCopies(wf));
}
// 15. Verify exact 20-round lifecycle matching extensionPersistence.ts logic
const GRAPH_CANONICAL_FIELDS = new Set([
  "id","revision","config","subgraphs","definitions","version","state",
  "last_node_id","last_link_id","groups","nodes","links","floatingLinks",
  "reroutes","extra","name","category","description","inputNode","outputNode",
  "inputs","outputs","widgets",
]);
function hydrate(data) {
  const namespaced = (data.extensions && typeof data.extensions === "object" && !Array.isArray(data.extensions))
    ? structuredClone(data.extensions) : {};
  const legacy = {};
  for (const k of Object.keys(data)) {
    if (k === "__proto__" || k === "extensions" || GRAPH_CANONICAL_FIELDS.has(k)) continue;
    legacy[k] = structuredClone(data[k]);
  }
  for (const k of Object.keys(legacy)) delete namespaced[k];
  return { legacy, namespaced };
}
function serialize(state, nodeCount) {
  const doc = makeWf({ last_node_id: 100 + nodeCount, nodes: [{ id: 1, val: nodeCount }] });
  const ext = { ...state.namespaced, ...state.legacy };
  if (Object.keys(ext).length) doc.extensions = structuredClone(ext);
  return doc;
}
function depthOf(obj) {
  let d = 0, cur = obj;
  while (cur?.extensions?.workflow) { d++; cur = cur.extensions.workflow; }
  return d;
}
// Unfixed simulation (setdefault wrapper + hydrate/serialize)
let curBad = makeWf({ nodes: [{ id: 1, val: 0 }], extensions: { seed_widgets: { "1": 0 } } });
const badSizes = [];
for (let r = 1; r <= 20; r++) {
  const st = hydrate(curBad);
  const ser = serialize(st, r);
  const sidecar = { ...ser, workflow: ser }; // payload.setdefault("workflow", workflow)
  const raw = JSON.stringify(sidecar);
  badSizes.push({ round: r, bytes: raw.length, depth: depthOf(ser), hasTop: "workflow" in sidecar });
  curBad = JSON.parse(raw);
}
// Fixed simulation (raw sidecar + removeSidecarWorkflowCopies on load)
let curGood = makeWf({ nodes: [{ id: 1, val: 0 }], extensions: { seed_widgets: { "1": 0 } } });
const goodSizes = [];
for (let r = 1; r <= 20; r++) {
  removeSidecarWorkflowCopies(curGood);
  const st = hydrate(curGood);
  const ser = serialize(st, r);
  const raw = JSON.stringify(ser);
  goodSizes.push({ round: r, bytes: raw.length, depth: depthOf(ser), hasTop: "workflow" in ser });
  curGood = JSON.parse(raw);
}
console.log(JSON.stringify({ lifecycle_20r_bad_final: badSizes.at(-1), lifecycle_20r_good_final: goodSizes.at(-1) }));
// Verify growth linearity & cumulative bytes on unfixed
const deltas = [];
for (let i = 1; i < badSizes.length; i++) deltas.push(badSizes[i].bytes - badSizes[i-1].bytes);
const totalBytes = badSizes.reduce((a, b) => a + b.bytes, 0);
console.log(JSON.stringify({ bad_delta_min: Math.min(...deltas), bad_delta_max: Math.max(...deltas), bad_cumulative_bytes: totalBytes, clean_single_bytes: goodSizes[0].bytes }));
// Verify idempotence on fixed (round 20 vs round 19 after normalizing val)
console.log(JSON.stringify({ good_round1_bytes: goodSizes[0].bytes, good_round20_bytes: goodSizes.at(-1).bytes }));
// Verify open-tab Save BEFORE reload keeps old chain
const openTab = makeWf({ extensions: { workflow: makeWf({ extensions: { workflow: makeWf() } }) } });
const savedWithoutReload = JSON.stringify(serialize(hydrate(openTab), 99));
console.log(JSON.stringify({ open_tab_save_without_reload_depth: depthOf(JSON.parse(savedWithoutReload)) }));
