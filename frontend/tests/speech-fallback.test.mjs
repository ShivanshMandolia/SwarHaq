import assert from "node:assert/strict";
import { test } from "node:test";
import { withSpeechFallback } from "../lib/speech-fallback.ts";

const hindi = { language: "hi", text: "कितने पीस हैं?", rate: 0.75, localOnly: true };

function providers(isNativeAvailable, nativePlay) {
  const calls = [];
  const compose = withSpeechFallback({
    hasVoice: isNativeAvailable,
    onAvailabilityChange: () => () => {},
    speak: async (request, signal, onStart) => {
      calls.push(["browser", request]);
      await nativePlay?.(signal, onStart);
      onStart("browser");
    },
  }, {
    hasVoice: () => true,
    onAvailabilityChange: () => () => {},
    speak: async (request, _signal, onStart) => {
      calls.push(["built-in", request]);
      onStart("built-in");
    },
  });
  return { compose, calls };
}

test("the built-in voice covers a missing local browser voice without changing language", async () => {
  const { compose, calls } = providers((_language, localOnly) => !localOnly);
  assert.equal(compose.hasVoice("hi", true), true);
  await compose.speak(hindi, new AbortController().signal,
    (source) => assert.equal(source, "built-in"));
  assert.deepEqual(calls, [["built-in", hindi]]);
});

test("a browser failure falls back on the same request, and the source preference skips the browser", async () => {
  const { compose, calls } = providers(() => true, () => { throw new Error("No audio"); });
  await compose.speak(hindi, new AbortController().signal, () => {});
  assert.deepEqual(calls, [["browser", hindi], ["built-in", hindi]]);
  const preferred = { ...hindi, preferBuiltIn: true };
  await compose.speak(preferred, new AbortController().signal, () => {});
  assert.deepEqual(calls.slice(2), [["built-in", preferred]]);
});

test("cancelling browser playback cannot start the fallback", async () => {
  const controller = new AbortController();
  const { compose, calls } = providers(() => true, () => {
    controller.abort();
    throw new Error("Stopped by the user");
  });
  await assert.rejects(compose.speak(hindi, controller.signal, () => {}));
  assert.deepEqual(calls, [["browser", hindi]]);
  await compose.speak(hindi, controller.signal, () => {});
  assert.deepEqual(calls, [["browser", hindi]]);
});

test("an error after audible playback does not repeat the line in another voice", async () => {
  const starts = [];
  const { compose, calls } = providers(() => true, (_signal, onStart) => {
    onStart("browser");
    throw new Error("Voice interrupted after starting");
  });
  await assert.rejects(compose.speak(hindi, new AbortController().signal, (voice) => starts.push(voice)));
  assert.deepEqual(starts, ["browser"]);
  assert.deepEqual(calls, [["browser", hindi]]);
});
