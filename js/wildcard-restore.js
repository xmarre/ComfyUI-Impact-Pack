import { app } from "../../scripts/app.js";

const WILDCARD_NODES = ["ImpactWildcardEncode", "ImpactWildcardProcessor"];

// The queue handler records the populated text of a run in the workflow it saves. Workflows
// where it did so only in `widgets_values` still hold the previous text and mode in
// `widgets_values_named`, which the frontend restores in preference.
function restoreQueuedWildcardValues(graphData) {
	for(const node of graphData?.nodes ?? []) {
		if(!WILDCARD_NODES.includes(node.type)) continue;

		const named = node.widgets_values_named;
		const [, populated_text, mode] = Array.isArray(node.widgets_values) ? node.widgets_values : [];
		if(named?.mode === "populate" && mode === "reproduce" && typeof populated_text === "string") {
			named.populated_text = populated_text;
			named.mode = mode;
		}
	}
}

app.registerExtension({
	name: "Comfy.Impack.WildcardRestore",
	beforeConfigureGraph: restoreQueuedWildcardValues
});
