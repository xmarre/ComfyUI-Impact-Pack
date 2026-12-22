import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const source = await readFile("/home/antigravity/review_work/impact_pr26/js/wildcard-restore.js", "utf8");
let extension;
new Function("app", source.replace(/^import .*$/m, ""))({ registerExtension: (v) => { extension = v; } });

// Simulate ComfyUI v1.63.0 getRestoredWidgetValue
function simulateRestore(node, widgetNames, namedValuesRestore = true) {
  const pos = Array.from(node.widgets_values ?? []);
  const named = node.widgets_values_named ? { ...node.widgets_values_named } : undefined;
  const restoreNamed = Boolean(named && namedValuesRestore);
  const out = {};
  for (let i = 0; i < widgetNames.length; i++) {
    const name = widgetNames[i];
    if (restoreNamed && named) {
      if (Object.hasOwn(named, name)) out[name] = named[name];
    } else if (i < pos.length) {
      out[name] = pos[i];
    }
  }
  return out;
}

const PROC_NAMES = ["wildcard_text", "populated_text", "mode", "seed", "Select to add Wildcard"];
const ENC_NAMES = ["wildcard_text", "populated_text", "mode", "Select to add LoRA", "Select to add Wildcard", "seed"];

const cases = [
  {
    name: "historical_qfn_style_processor_repaired",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__ __b__", "expanded text here", "reproduce", 42, "Select"],
      widgets_values_named: { wildcard_text: "__a__ __b__", populated_text: "__a__ __b__", mode: "populate", seed: 42, "Select to add Wildcard": "Select" } },
    names: PROC_NAMES,
  },
  {
    name: "encode_historical_repaired",
    node: { id: 12, type: "ImpactWildcardEncode",
      widgets_values: ["__a__", "expanded enc", "reproduce", "Select LoRA", "Select WC", 7],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", mode: "populate", "Select to add LoRA": "Select LoRA", "Select to add Wildcard": "Select WC", seed: 7 } },
    names: ENC_NAMES,
  },
  {
    name: "missing_named_mode_not_repaired_leaves_stale_populated_text",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "expanded", "reproduce", 42, "Select"],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "missing_named_populated_text_repaired",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "expanded", "reproduce", 42, "Select"],
      widgets_values_named: { wildcard_text: "__a__", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "reordered_positional_widgets_corrupts_named",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "oops_wrong_slot_val", "reproduce", "actual_expanded_if_reordered"],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "orig", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "empty_string_populated_text_repaired",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "", "reproduce", 42],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "old", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "both_named_and_pos_mode_reproduce_keeps_named",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "pos_text", "reproduce", 42],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "named_edited", mode: "reproduce", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "named_fixed_pos_reproduce_keeps_named",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "pos_text", "reproduce", 42],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "user_fixed", mode: "fixed", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "both_contain_tokens_named_populate_pos_reproduce",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "__b__", "reproduce", 42],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "subgraph_node_not_touched_by_restore_hook",
    node: null,
    graph: {
      nodes: [],
      definitions: { subgraphs: [{ id: "sg", nodes: [{
        id: 5, type: "ImpactWildcardProcessor",
        widgets_values: ["__a__", "expanded", "reproduce", 42],
        widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", mode: "populate", seed: 42 },
      }] }] },
    },
    names: PROC_NAMES,
  },
  {
    name: "legacy_bool_mode_not_matched",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "expanded", true, 42],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "named_values_restore_false_uses_positional",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", "expanded", "reproduce", 42],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
    namedRestore: false,
  },
  {
    name: "non_string_positional_populated_text_ignored",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: ["__a__", 12345, "reproduce", 42],
      widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
  },
  {
    name: "dict_shaped_widgets_values_ignored_without_throw",
    node: { id: 56, type: "ImpactWildcardProcessor",
      widgets_values: { wildcard_text: "__a__", populated_text: "exp", mode: "reproduce" },
      widgets_values_named: { wildcard_text: "__a__", populated_text: "__a__", mode: "populate", seed: 42 } },
    names: PROC_NAMES,
  },
];

for (const c of cases) {
  const g = c.graph ? structuredClone(c.graph) : { nodes: [structuredClone(c.node)] };
  extension.beforeConfigureGraph(g);
  const target = c.graph ? g.definitions.subgraphs[0].nodes[0] : g.nodes[0];
  const restored = simulateRestore(target, c.names, c.namedRestore ?? true);
  console.log(JSON.stringify({
    case: c.name,
    after_named: { populated_text: target.widgets_values_named?.populated_text, mode: target.widgets_values_named?.mode },
    restored: { populated_text: restored.populated_text, mode: restored.mode },
  }));
}
