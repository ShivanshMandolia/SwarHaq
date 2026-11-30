import type { Language } from "./guidance";
import type { SpeechProvider } from "./speech-engine";

const locales = { en: "en-IN", hi: "hi-IN" };

export function createBrowserSpeechProvider(
  synth: Pick<
    SpeechSynthesis,
    | "getVoices"
    | "speak"
    | "cancel"
    | "addEventListener"
    | "removeEventListener"
  >,
  makeUtterance: (text: string) => SpeechSynthesisUtterance,
): SpeechProvider {
  function selectVoice(language: Language, localOnly: boolean) {
    const candidates = synth
      .getVoices()
      .filter(
        (voice) =>
          voice.lang.toLowerCase().split(/[-_]/)[0] === language &&
          (!localOnly || voice.localService),
      );
    return (
      candidates.find(
        (voice) => voice.localService && voice.lang === locales[language],
      ) ??
      candidates.find((voice) => voice.localService) ??
      candidates.find((voice) => voice.lang === locales[language]) ??
      candidates[0]
    );
  }

  return {
    hasVoice: (language, localOnly) =>
      Boolean(selectVoice(language, localOnly)),
    onAvailabilityChange(listener) {
      synth.addEventListener("voiceschanged", listener);
      return () => synth.removeEventListener("voiceschanged", listener);
    },
    async speak({ text, language, rate, localOnly }, signal, onStart) {
      if (signal.aborted) return;
      const voice = selectVoice(language, localOnly);
      if (!voice) throw new Error("No suitable voice");
      const utterance = makeUtterance(text);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.rate = rate;

      await new Promise<void>((resolve, reject) => {
        let started = false;
        let closed = false;
        let timeout = setTimeout(onTimeout, 2200);
        function onTimeout() {
          if (closed) return;
          cleanup();
          synth.cancel();
          reject(new Error("Speech playback timed out"));
        }
        function cleanup() {
          closed = true;
          clearTimeout(timeout);
          signal.removeEventListener("abort", onAbort);
          utterance.onstart = null;
          utterance.onend = null;
          utterance.onerror = null;
          utterance.onboundary = null;
        }
        function markStarted() {
          if (started || closed) return;
          started = true;
          clearTimeout(timeout);
          timeout = setTimeout(onTimeout, Math.max(15000, text.length * 180 / rate));
          onStart?.("browser");
        }
        utterance.onstart = markStarted;
        utterance.onboundary = markStarted;
        function onAbort() {
          if (closed) return;
          cleanup();
          synth.cancel();
          resolve();
        }
        utterance.onend = () => {
          if (closed) return;
          cleanup();
          if (started) resolve();
          else reject(new Error("Browser speech ended before starting"));
        };
        utterance.onerror = (event) => {
          if (closed) return;
          cleanup();
          synth.cancel();
          reject(event?.error === "not-allowed"
            ? new DOMException("Speech playback needs a user gesture", "NotAllowedError")
            : new Error("Speech playback failed"));
        };
        signal.addEventListener("abort", onAbort, { once: true });
        try {
          synth.speak(utterance);
        } catch (error) {
          cleanup();
          reject(error);
        }
      });
    },
  };
}

export function browserSpeechProvider() {
  if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window))
    return null;
  return createBrowserSpeechProvider(
    window.speechSynthesis,
    (text) => new SpeechSynthesisUtterance(text),
  );
}
