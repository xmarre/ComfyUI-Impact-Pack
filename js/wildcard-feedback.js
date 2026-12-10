// Live wildcard feedback belongs to one node object and its latest submitted state.
// Do not persist the receipt: a restored/copied node must not inherit pending feedback.
function randomReceipt() {
    return Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)),
        value => value.toString(16).padStart(2, "0")).join("");
}

function widget(node, name) {
    return node.widgets?.find(w => w.name === name);
}

function snapshot(node) {
    return ["wildcard_text", "populated_text", "mode", "wildcard_provenance"]
        .map(name => widget(node, name)?.value);
}

export function createWildcardFeedbackTracker(makeReceipt = randomReceipt) {
    const pending = new WeakMap();
    return {
        issue(node) {
            pending.delete(node);
            const state = snapshot(node);
            if (state[2] !== "populate" && state[2] !== "reproduce") return "";
            const id = makeReceipt();
            pending.set(node, { id, graph: node.graph, state });
            return id;
        },
        apply(graph, data) {
            const node = graph?._nodes_by_id?.[data?.node_id];
            if (node?.comfyClass !== "ImpactWildcardProcessor") return false;
            const receipt = pending.get(node);
            if (!receipt || receipt.id !== data.feedback_id || receipt.graph !== graph ||
                node.graph !== graph) return false;
            // Consume once, even if an edit or a mode change invalidated the submission.
            pending.delete(node);
            if (!snapshot(node).every((value, i) => value === receipt.state[i])) return false;
            const populated = widget(node, "populated_text");
            const record = widget(node, "wildcard_provenance");
            const mode = widget(node, "mode");
            if (!populated || !record || !mode || data.mode !== "populate") return false;
            const hasText = Object.hasOwn(data, "populated_text");
            const hasRecord = Object.hasOwn(data, "wildcard_provenance");
            if (hasText !== hasRecord || (hasText &&
                (typeof data.populated_text !== "string" || typeof data.wildcard_provenance !== "string"))) return false;
            // Populate sends the pair atomically; reproduce only resets the mode.
            if (hasText !== (receipt.state[2] === "populate")) return false;
            if (hasText) {
                populated.value = data.populated_text;
                record.value = data.wildcard_provenance;
            }
            mode.value = "populate";
            return true;
        }
    };
}
