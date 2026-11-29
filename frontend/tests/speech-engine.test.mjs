import assert from "node:assert/strict";
import { test } from "node:test";
import { createSpeechPlayer } from "../lib/speech-engine.ts";

const guidance = {
  text: { en: "Review the draft.", hi: "मसौदा जाँचें।" },
  details: { en: "25 pieces at 80 rupees.", hi: "25 पीस, 80 रुपये प्रति पीस।" },
};
const english = { lang: "en-IN", localService: true };
const hindi = { lang: "hi-IN", localService: true };
const remoteHindi = { lang: "hi-IN", localService: false };

function fixture(voices) {
  const events = [];
  const failures = [];
  const spoken = [];
  const player = createSpeechPlayer(
    {
      getVoices: () => voices,
      speak: (utterance) => {
        events.push("speak");
        spoken.push(utterance);
      },
      cancel: () => events.push("cancel"),
    },
    (text) => ({ text }),
    (failure) => failures.push(failure),
  );
  return { player, events, spoken, failures };
}

test("general playback uses the selected language and omits private details", () => {
  const { player, spoken } = fixture([english, hindi]);
  player.play(guidance, "hi");
  assert.equal(spoken[0].text, guidance.text.hi);
  assert.equal(spoken[0].voice, hindi);
  player.play(guidance, "en", true);
  assert.equal(spoken[1].text, guidance.details.en);
  assert.equal(spoken[1].voice, english);
});

test("private playback requires a local voice and never uses another language", () => {
  const { player, spoken, failures } = fixture([english, remoteHindi]);
  player.play(guidance, "hi", true);
  assert.equal(spoken.length, 0);
  assert.equal(failures.at(-1), "privateVoice");
  player.play(guidance, "hi");
  assert.equal(spoken[0].voice, remoteHindi);
  assert.equal(spoken[0].text, guidance.text.hi);
  const missing = fixture([english]);
  missing.player.play(guidance, "hi");
  assert.equal(missing.spoken.length, 0);
});

test("replacement and stop cancel playback and ignore late cancelled events", () => {
  const { player, events, spoken, failures } = fixture([english]);
  player.play(guidance, "en");
  player.play(guidance, "en");
  spoken[0].onerror();
  assert.equal(failures.at(-1), null);
  player.stop();
  spoken[1].onerror();
  assert.equal(failures.at(-1), null);
  assert.deepEqual(events, ["speak", "cancel", "speak", "cancel"]);
});
