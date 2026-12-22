// Run with: node --test tests/test_wildcard_feedback.mjs
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../js/wildcard-feedback.js", import.meta.url), "utf8");
const { createWildcardFeedbackTracker } = await import("data:text/javascript;base64," +
    Buffer.from(source).toString("base64"));

function workflow(mode = "populate") {
    const graph = { _nodes_by_id: {} };
    const node = { graph, id: 5, comfyClass: "ImpactWildcardProcessor",
        widgets: ["wildcard_text", "populated_text", "mode", "wildcard_provenance"].map((name, i) =>
            ({ name, value: ["__positions__", "old", mode, "old-record"][i] })) };
    graph._nodes_by_id[5] = node;
    return { graph, node };
}
function feedback(id, pair = true) {
    return { node_id: "5", feedback_id: id, mode: "populate",
        ...(pair ? { populated_text: "new", wildcard_provenance: "new-record" } : {}) };
}
const values = node => node.widgets.map(w => w.value);
function tracker() {
    let n = 0;
    return createWildcardFeedbackTracker(() => String(++n).padStart(32, "0"));
}

test("same node id in another workflow cannot consume a receipt", () => {
    const t = tracker(), a = workflow(), b = workflow();
    const id = t.issue(a.node);
    t.issue(b.node);
    const before = values(b.node);
    assert.equal(t.apply(b.graph, feedback(id)), false);
    assert.deepEqual(values(b.node), before);
    assert.equal(t.apply(a.graph, feedback(id)), true);
    assert.deepEqual(values(a.node), ["__positions__", "new", "populate", "new-record"]);
    assert.equal(t.apply(a.graph, feedback(id)), false);
});

test("replaced node, superseded request, or user edit cannot receive stale state", () => {
    const t = tracker(), a = workflow();
    const first = t.issue(a.node), second = t.issue(a.node);
    assert.equal(t.apply(a.graph, feedback(first)), false);
    a.node.widgets[0].value = "edited template";
    assert.equal(t.apply(a.graph, feedback(second)), false);
    const third = t.issue(a.node);
    const replacement = workflow().node;
    replacement.graph = a.graph;
    a.graph._nodes_by_id[5] = replacement;
    assert.equal(t.apply(a.graph, feedback(third)), false);
    assert.equal(replacement.widgets[1].value, "old");
});

test("incomplete pairs never update; reproduce resets only mode; fixed cancels pending", () => {
    const t = tracker(), a = workflow();
    const id = t.issue(a.node);
    const data = feedback(id);
    delete data.wildcard_provenance;
    assert.equal(t.apply(a.graph, data), false);
    assert.deepEqual(values(a.node), ["__positions__", "old", "populate", "old-record"]);
    a.node.widgets[2].value = "reproduce";
    assert.equal(t.apply(a.graph, feedback(t.issue(a.node), false)), true);
    assert.deepEqual(values(a.node), ["__positions__", "old", "populate", "old-record"]);
    const pending = t.issue(a.node);
    a.node.widgets[2].value = "fixed";
    assert.equal(t.issue(a.node), "");
    assert.equal(t.apply(a.graph, feedback(pending)), false);
});


test("live receipt uses a fresh 128-bit identifier; edited record or mode invalidates it", () => {
    const t = createWildcardFeedbackTracker(), a = workflow();
    const first = t.issue(a.node), second = t.issue(a.node);
    assert.match(first, /^[0-9a-f]{32}$/);
    assert.match(second, /^[0-9a-f]{32}$/);
    assert.notEqual(first, second);
    a.node.widgets[3].value = "edited-record";
    assert.equal(t.apply(a.graph, feedback(second)), false);
    assert.equal(a.node.widgets[3].value, "edited-record");
    const third = t.issue(a.node);
    a.node.widgets[2].value = "fixed";
    assert.equal(t.apply(a.graph, feedback(third)), false);
    assert.equal(a.node.widgets[2].value, "fixed");
});
