import { test } from "node:test";
import assert from "node:assert/strict";
import { isReviewDecision, stripSpokenSend, wisprFlowDesktop } from "../lib/voice-input.ts";
import { createSpeechPlayer } from "../lib/speech-engine.ts";

test("a trusted insertion with an explicit terminal marker offers one turn", () => {
  const { fromInsertion } = wisprFlowDesktop;
  assert.equal(fromInsertion("show A104, Bhejo.", "", true), "show A104");
  assert.equal(fromInsertion("हाँ, भेजो।", "", true), "हाँ");
  assert.equal(fromInsertion("bhejo", "balance A104", true), "balance A104");
  assert.equal(stripSpokenSend("payment A104 1520 reference CASH-1"), "payment A104 1520 reference CASH-1");
});

test("ordinary and untrusted insertions, incomplete markers, and multi-command paste do not submit", () => {
  const { fromInsertion } = wisprFlowDesktop;
  for (const line of ["show A104", "show A104 bhej", "show A104 bhejo now", "show A104\nhaan bhejo", "bhejo"]) {
    assert.equal(fromInsertion(line, "", true), null, line);
  }
  assert.equal(fromInsertion("haan bhejo", "", false), null);
  assert.equal(fromInsertion("haan bhejo", "another unfinished instruction", true), null);
  assert.equal(fromInsertion("bhejo", "quantity 24\nhaan", true), null);
});

test("the input-event fallback accepts only a committed native paste with the marker", () => {
  const fromEdit = wisprFlowDesktop.fromPasteEdit;
  const paste = { inputType: "insertFromPaste", isTrusted: true, isComposing: false };
  assert.equal(fromEdit("show S001 bhejo", "", paste), "show S001");
  assert.equal(fromEdit("show S001भेजो", "show S001", paste), "show S001");
  assert.equal(fromEdit("show S001 bhejo", "", { ...paste, inputType: "insertText" }), null);
  assert.equal(fromEdit("show S001 bhejo", "", { ...paste, isTrusted: false }), null);
  assert.equal(fromEdit("show S001 bhejo", "", { ...paste, isComposing: true }), null);
  assert.equal(fromEdit("show S001", "", paste), null);
});

test("opt-in auto-send accepts a completed English, Hindi or separate confirmation turn without a marker", () => {
  const { fromInsertion, fromPasteEdit } = wisprFlowDesktop;
  const paste = { inputType: "insertFromPaste", isTrusted: true, isComposing: false };
  assert.equal(fromInsertion("show S001", "", true, true), "show S001");
  assert.equal(fromInsertion("मेरा हिसाब खोलो।", "", true, true), "मेरा हिसाब खोलो।");
  assert.equal(fromInsertion("haan", "", true, true), "haan");
  assert.equal(fromPasteEdit("show S001", "", paste, true), "show S001");
  assert.equal(fromInsertion("show S001", "", true), null);
});

test("auto-send still excludes typing, synthetic and multiline input, and existing text", () => {
  const { fromInsertion, fromPasteEdit } = wisprFlowDesktop;
  assert.equal(fromInsertion("show S001", "", false, true), null);
  assert.equal(fromInsertion("show S001\nhaan", "", true, true), null);
  assert.equal(fromInsertion("show S001", "rate 80", true, true), null);
  assert.equal(fromPasteEdit("show S001", "", { inputType: "insertText", isTrusted: true, isComposing: false }, true), null);
  assert.equal(fromPasteEdit("show S001", "", { inputType: "insertFromPaste", isTrusted: true, isComposing: true }, true), null);
});

test("whole-turn decisions wait for Send while spoken corrections can continue", () => {
  for (const decision of ["हाँ।", "Yes!", "नहीं, भेजो।", "cancel"]) {
    assert.equal(isReviewDecision(decision), true, decision);
  }
  for (const correction of ["Nahi, 30 nahi 35 piece hain", "Set the deadline for Friday", ""]) {
    assert.equal(isReviewDecision(correction), false, correction);
  }
});

test("speech startup, completion and loss of a voice report distinct events", async () => {
  const events = [];
  let available = true;
  let finish;
  const player = createSpeechPlayer({
    hasVoice: () => available,
    onAvailabilityChange: () => () => {},
    speak: (_request, _signal, onStart) => {
      onStart();
      return new Promise((resolve) => { finish = resolve; });
    },
  }, () => {}, (active) => events.push(active ? "locked" : "ready"));
  const guide = { text: { en: "Your turn", hi: "आपकी बारी" } };
  const result = player.play(guide, "en", 1, false, (stage) => events.push(stage));
  assert.deepEqual(events, ["locked", "started"]);
  finish();
  await result;
  available = false;
  await player.play(guide, "hi", 1, false, (stage) => events.push(stage));
  assert.deepEqual(events, ["locked", "started", "completed", "ready", "voice unavailable"]);
});
