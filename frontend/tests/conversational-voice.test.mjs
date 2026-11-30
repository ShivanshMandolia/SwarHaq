import { test } from "node:test";
import assert from "node:assert/strict";
import { combineFinals, createLiveVoiceSession } from "../lib/live-voice.ts";
import { normalizeForSpeech, numberWords } from "../lib/speech-normalize.ts";

test("preserve phrases spoken across stable fragments without repeating the recognizer's cumulative results", () => {
  assert.equal(combineFinals(["Aslam gave", "Aslam gave", "twenty-five pieces"]), "Aslam gave twenty-five pieces");
  assert.equal(combineFinals(["Aslam gave", "Aslam gave twenty-five", "pieces"]), "Aslam gave twenty-five pieces");
  assert.equal(combineFinals(["HaAn Ji", "haan ji"]), "HaAn Ji");
});

test("speak Hindi quantities, currency and dates while preserving identifiers", () => {
  assert.equal(numberWords(12, "hi"), "बारह");
  assert.equal(numberWords(30, "hi"), "तीस");
  assert.equal(normalizeForSpeech("A104/04, 25 blouse at ₹80. ₹960, ₹1,520 and ₹2,000. ₹12.50 due 2026-12-04.", "hi"),
    "A104/शून्य चार, पच्चीस ब्लाउज़ at अस्सी रुपये. नौ सौ साठ रुपये, एक हज़ार पाँच सौ बीस रुपये and दो हज़ार रुपये. बारह रुपये पचास पैसे due चार दिसंबर दो हज़ार छब्बीस.");
  assert.equal(normalizeForSpeech("A104 pays ₹1,520 and ₹12.50", "en"),
    "A104 pays one thousand five hundred twenty rupees and twelve rupees and fifty paise");
});

function simulateMicrophone() {
  const states = [];
  const microphones = [];
  const failures = [];
  const turns = [];
  const pending = new Map();
  let timer = 0;
  const options = { current: {
    language: "hi", active: true, busy: false, speaking: false,
    wantsTurn: () => true,
    send: async (text) => { turns.push(text); },
    onFailure: (failure) => { failures.push(failure); },
  } };
  class Microphone {
    start() {
      microphones.push(this);
      this.onstart();
    }
    abort() {
      this.aborted = true;
      this.onend();
    }
    speak(resultIndex, ...texts) {
      this.onresult({ resultIndex, results: texts.map((transcript) => ({ isFinal: true, 0: { transcript } })) });
    }
  }
  const session = createLiveVoiceSession(Microphone, options, (state) => states.push(state), () => {}, {
    setTimeout: (action) => {
      pending.set(++timer, action);
      return timer;
    },
    clearTimeout: (id) => pending.delete(id),
  });
  async function tick() {
    const [entry] = pending;
    assert.ok(entry, "expected a scheduled microphone callback");
    const [id, action] = entry;
    pending.delete(id);
    action();
    await Promise.resolve();
  }
  return { states, microphones, failures, turns, pending, options, session, tick };
}

test("recognition submits stable finals once and restarts after speech", async () => {
  const mic = simulateMicrophone();
  await mic.tick();
  const [first] = mic.microphones;
  assert.equal(first.lang, "hi-IN");
  first.speak(0, "पच्चीस");
  first.speak(1, "पच्चीस", "ब्लाउज़");
  await mic.tick();
  assert.deepEqual(mic.turns, ["पच्चीस ब्लाउज़"]);
  assert.equal(first.aborted, true);
  mic.options.current.speaking = true;
  await mic.tick();
  assert.equal(mic.states.at(-1), "speaking");
  assert.equal(mic.microphones.length, 1);
  mic.options.current.speaking = false;
  await mic.tick();
  assert.equal(mic.states.at(-1), "paused");
  assert.equal(mic.microphones.length, 1);
  await mic.tick();
  const second = mic.microphones[1];
  second.speak(0, "पच्चीस ब्लाउज़");
  second.onend();
  await mic.tick();
  assert.equal(mic.turns.length, 1);
  await mic.tick();
  assert.equal(mic.microphones.length, 3);
  mic.session.stop();
  assert.equal(mic.pending.size, 0);
  assert.equal(mic.microphones[2].aborted, true);
});

test("permission errors stop capture and repeated empty restarts are bounded", async () => {
  const denied = simulateMicrophone();
  await denied.tick();
  denied.microphones[0].onerror({ error: "not-allowed" });
  assert.deepEqual(denied.failures, ["not-allowed"]);
  assert.equal(denied.pending.size, 0);

  const restarts = simulateMicrophone();
  for (let i = 0; i < 4; i++) {
    await restarts.tick();
    restarts.microphones[i].onend();
  }
  assert.deepEqual(restarts.failures, ["restart"]);
  assert.equal(restarts.pending.size, 0);
});
