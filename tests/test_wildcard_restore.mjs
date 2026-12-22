// Run with: node --test tests/test_wildcard_restore.mjs
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../js/wildcard-restore.js", import.meta.url), "utf8");
let extension;
new Function("app", source.replace(/^import .*$/m, ""))({ registerExtension: (value) => { extension = value; } });

const saved = (positional, named, type = "ImpactWildcardProcessor") => ({ nodes: [{
	id: 5, type,
	widgets_values: ["__positions__", ...positional, 21],
	widgets_values_named: { wildcard_text: "__positions__", populated_text: named[0], mode: named[1], seed: 21 },
}] });

function load(graphData) {
	extension.beforeConfigureGraph(graphData);
	const { populated_text, mode } = graphData.nodes[0].widgets_values_named;
	return [populated_text, mode];
}

test("restores the text and mode of the run that saved the workflow", () => {
	for(const type of ["ImpactWildcardEncode", "ImpactWildcardProcessor"])
		assert.deepEqual(load(saved(["standing", "reproduce"], ["old", "populate"], type)), ["standing", "reproduce"]);
});

test("keeps named values that the queue handler did not leave behind", () => {
	assert.deepEqual(load(saved(["b", "reproduce"], ["a", "reproduce"])), ["a", "reproduce"]);
	assert.deepEqual(load(saved(["b", "populate"], ["a", "populate"])), ["a", "populate"]);
	assert.deepEqual(load(saved(["b", "reproduce"], ["a", "fixed"])), ["a", "fixed"]);
	assert.deepEqual(load(saved(["b", "reproduce"], ["a", "populate"], "Other")), ["a", "populate"]);
});

test("accepts graphs without nodes or named values", () => {
	for(const graphData of [undefined, {}, { nodes: [{ type: "ImpactWildcardProcessor" }] }])
		assert.doesNotThrow(() => extension.beforeConfigureGraph(graphData));
});
