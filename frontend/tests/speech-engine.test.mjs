import assert from "node:assert/strict";
import { test } from "node:test";
import { createSpeechPlayer } from "../lib/speech-engine.ts";
import { createBrowserSpeechProvider } from "../lib/browser-speech.ts";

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
  const browserEvents = new EventTarget();
  const provider = createBrowserSpeechProvider(
    {
      getVoices: () => voices,
      speak: (utterance) => {
        events.push("speak");
        spoken.push(utterance);
      },
      cancel: () => events.push("cancel"),
      addEventListener: browserEvents.addEventListener.bind(browserEvents),
      removeEventListener:
        browserEvents.removeEventListener.bind(browserEvents),
    },
    (text) => ({ text }),
  );
  const player = createSpeechPlayer(provider, (failure) =>
    failures.push(failure),
  );
  return { player, provider, browserEvents, events, spoken, failures };
}

test("playback uses the selected language and speed, and details need a separate call", async () => {
  const { player, spoken } = fixture([english, hindi]);
  const first = player.play(guidance, "hi", 0.75);
  assert.equal(spoken[0].text, guidance.text.hi);
  assert.equal(spoken[0].voice, hindi);
  assert.equal(spoken[0].rate, 0.75);
  const second = player.play(guidance, "en", 1.25, true);
  assert.equal(spoken[1].text, guidance.details.en);
  assert.equal(spoken[1].voice, english);
  assert.equal(spoken[1].rate, 1.25);
  spoken[1].onstart();
  spoken[1].onend();
  await Promise.all([first, second]);
});

test("private playback requires a local voice and never uses another language", async () => {
  const { player, spoken, failures } = fixture([english, remoteHindi]);
  await player.play(guidance, "hi", 1, true);
  assert.equal(spoken.length, 0);
  assert.equal(failures.at(-1), "privateVoice");
  const publicPlayback = player.play(guidance, "hi", 1);
  assert.equal(spoken[0].voice, remoteHindi);
  assert.equal(spoken[0].text, guidance.text.hi);
  const missing = fixture([english]);
  await missing.player.play(guidance, "hi", 1);
  assert.equal(missing.spoken.length, 0);
  player.stop();
  await publicPlayback;
});

test("replacement and stop cancel playback and ignore late cancelled events", async () => {
  const { player, events, spoken, failures } = fixture([english]);
  const first = player.play(guidance, "en", 1);
  const lateFirstError = spoken[0].onerror;
  const second = player.play(guidance, "en", 1);
  lateFirstError();
  assert.equal(failures.at(-1), null);
  const lateSecondError = spoken[1].onerror;
  player.stop();
  lateSecondError();
  await Promise.all([first, second]);
  assert.equal(failures.at(-1), null);
  assert.deepEqual(events, ["speak", "cancel", "speak", "cancel"]);
});

test("browser provider detects voices that load after startup", () => {
  const voices = [english];
  const { provider, browserEvents } = fixture(voices);
  const availability = [];
  const unsubscribe = provider.onAvailabilityChange(() =>
    availability.push(provider.hasVoice("hi", false)),
  );
  assert.equal(provider.hasVoice("hi", false), false);
  voices.push(hindi);
  browserEvents.dispatchEvent(new Event("voiceschanged"));
  unsubscribe();
  browserEvents.dispatchEvent(new Event("voiceschanged"));
  assert.deepEqual(availability, [true]);
});

test("a playback failure preserves the text fallback", async () => {
  const { player, spoken, failures } = fixture([english]);
  const playback = player.play(guidance, "en", 1);
  spoken[0].onerror();
  await playback;
  assert.equal(failures.at(-1), "playback");
  assert.equal(guidance.text.en, "Review the draft.");
});

test("a browser that ends an utterance without starting it reports a failure", async () => {
  const { player, spoken, failures } = fixture([english]);
  const playback = player.play(guidance, "en", 1);
  spoken[0].onend();
  await playback;
  assert.equal(failures.at(-1), "playback");
});
