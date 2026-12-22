import { app } from "../../scripts/app.js";

const WILDCARD_NODES = ["ImpactWildcardEncode", "ImpactWildcardProcessor"];

// The queue handler records the populated text of a run in the workflow it saves. Workflows
// where it did so only in `widgets_values` still hold the previous text and mode in
// `widgets_values_named`, which the frontend restores in preference.
function restoreQueuedWildcardValues(graphData) {
	// Only the two queue-written fields may differ in the historical layout.
	if(!Array.isArray(graphData?.nodes)) return;
	for(const node of graphData.nodes) {
		if(!WILDCARD_NODES.includes(node?.type)) continue;
		const named = node.widgets_values_named;
		const values = node.widgets_values;
		if(!Array.isArray(values) || !named || typeof named !== "object" || Array.isArray(named)) continue;
		if(!["wildcard_text", "populated_text", "mode", "seed"].every(key => Object.hasOwn(named, key))) continue;
		const [template, populated_text, mode] = values;
		// Encode has two selectors before the seed. Processor places its selector after it.
		const seed = values[node.type === "ImpactWildcardEncode" ? 5 : 3];
		if(!Number.isInteger(seed)) continue;
		if(typeof template !== "string" || template !== named.wildcard_text || seed !== named.seed ||
			typeof populated_text !== "string" || typeof named.populated_text !== "string" ||
			named.mode !== "populate" || mode !== "reproduce") continue;
		node.widgets_values_named = { ...named, populated_text, mode };
	}
}

app.registerExtension({
	name: "Comfy.Impack.WildcardRestore",
	beforeConfigureGraph: restoreQueuedWildcardValues
});
