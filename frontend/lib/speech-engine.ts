import type { Guidance, Language } from "./guidance";

export const speechRates = [0.75, 1, 1.25] as const;
export type SpeechRate = (typeof speechRates)[number];
export type PlaybackFailure = "playback" | "privateVoice";

export type SpeechRequest = {
  text: string;
  language: Language;
  rate: SpeechRate;
  localOnly: boolean;
};

export interface SpeechProvider {
  hasVoice(language: Language, localOnly: boolean): boolean;
  onAvailabilityChange(listener: () => void): () => void;
  speak(request: SpeechRequest, signal: AbortSignal): Promise<void>;
}

export function createSpeechPlayer(
  provider: SpeechProvider,
  reportFailure: (failure: PlaybackFailure | null) => void,
) {
  let active: AbortController | null = null;

  function stop() {
    const previous = active;
    active = null;
    previous?.abort();
  }

  async function play(
    guidance: Guidance,
    language: Language,
    rate: SpeechRate,
    privateDetails = false,
  ) {
    stop();
    reportFailure(null);
    const text = (privateDetails ? guidance.details : guidance.text)?.[
      language
    ];
    if (!text) return;
    if (!provider.hasVoice(language, privateDetails)) {
      if (privateDetails) reportFailure("privateVoice");
      return;
    }
    const controller = new AbortController();
    active = controller;
    try {
      await provider.speak(
        { text, language, rate, localOnly: privateDetails },
        controller.signal,
      );
    } catch {
      if (!controller.signal.aborted) reportFailure("playback");
    } finally {
      if (active === controller) active = null;
    }
  }

  return { play, stop };
}
