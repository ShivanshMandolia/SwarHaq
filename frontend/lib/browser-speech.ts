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
    async speak({ text, language, rate, localOnly }, signal) {
      if (signal.aborted) return;
      const voice = selectVoice(language, localOnly);
      if (!voice) throw new Error("No suitable voice");
      const utterance = makeUtterance(text);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.rate = rate;

      await new Promise<void>((resolve, reject) => {
        function cleanup() {
          signal.removeEventListener("abort", onAbort);
          utterance.onend = null;
          utterance.onerror = null;
        }
        function onAbort() {
          cleanup();
          synth.cancel();
          resolve();
        }
        utterance.onend = () => {
          cleanup();
          resolve();
        };
        utterance.onerror = () => {
          cleanup();
          reject(new Error("Speech playback failed"));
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
