import type { Guidance, Language } from "./guidance";

const locales = { en: "en-IN", hi: "hi-IN" };
export type PlaybackFailure = "playback" | "privateVoice";

export function selectVoice(
  voices: SpeechSynthesisVoice[],
  language: Language,
  localOnly = false,
) {
  const candidates = voices.filter(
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

export function createSpeechPlayer(
  synth: Pick<SpeechSynthesis, "getVoices" | "speak" | "cancel">,
  makeUtterance: (text: string) => SpeechSynthesisUtterance,
  reportFailure: (failure: PlaybackFailure | null) => void,
) {
  let current: SpeechSynthesisUtterance | null = null;

  function stop() {
    if (!current) return;
    current = null;
    synth.cancel();
  }

  function play(
    guidance: Guidance,
    language: Language,
    privateDetails = false,
  ) {
    stop();
    reportFailure(null);
    const phrase = (privateDetails ? guidance.details : guidance.text)?.[
      language
    ];
    if (!phrase) return;
    const voice = selectVoice(synth.getVoices(), language, privateDetails);
    if (!voice) {
      if (privateDetails) reportFailure("privateVoice");
      return;
    }
    const utterance = makeUtterance(phrase);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.9;
    function finish(failed: boolean) {
      if (current !== utterance) return;
      current = null;
      if (failed) reportFailure("playback");
    }
    utterance.onend = () => finish(false);
    utterance.onerror = () => finish(true);
    current = utterance;
    try {
      synth.speak(utterance);
    } catch {
      finish(true);
    }
  }

  return { play, stop };
}
