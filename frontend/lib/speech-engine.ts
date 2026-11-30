import type { Guidance, Language } from "./guidance";

export const speechRates = [0.75, 1, 1.25] as const;
export type SpeechRate = (typeof speechRates)[number];
export type PlaybackFailure = "playback" | "privateVoice";
export type PlaybackState =
  | "submitted"
  | "started"
  | "completed"
  | "stopped"
  | "error"
  | "voice unavailable"
  | "muted"
  | "suppressed";

export type SpeechRequest = {
  text: string;
  language: Language;
  rate: SpeechRate;
  localOnly: boolean;
};

export interface SpeechProvider {
  hasVoice(language: Language, localOnly: boolean): boolean;
  onAvailabilityChange(listener: () => void): () => void;
  speak(request: SpeechRequest, signal: AbortSignal, onStart: () => void): Promise<void>;
}

export function createSpeechPlayer(
  provider: SpeechProvider,
  reportFailure: (failure: PlaybackFailure | null) => void,
  setActive: (active: boolean) => void = () => {},
) {
  let active: { controller: AbortController; stopped: () => void } | null = null;

  function stop() {
    const previous = active;
    active = null;
    if (previous) {
      previous.controller.abort();
      previous.stopped();
      setActive(false);
    }
  }

  async function play(
    guidance: Guidance,
    language: Language,
    rate: SpeechRate,
    privateDetails = false,
    report: (state: PlaybackState) => void = () => {},
  ) {
    stop();
    reportFailure(null);
    const text = (privateDetails ? guidance.details : guidance.text)?.[
      language
    ];
    if (!text) return;
    if (!provider.hasVoice(language, privateDetails)) {
      if (privateDetails) reportFailure("privateVoice");
      report("voice unavailable");
      return;
    }
    const controller = new AbortController();
    active = { controller, stopped: () => report("stopped") };
    setActive(true);
    try {
      await provider.speak(
        { text, language, rate, localOnly: privateDetails },
        controller.signal,
        () => {
          if (active?.controller === controller) report("started");
        },
      );
      if (active?.controller === controller) report("completed");
    } catch {
      if (!controller.signal.aborted) {
        reportFailure("playback");
        report("error");
      }
    } finally {
      if (active?.controller === controller) {
        active = null;
        setActive(false);
      }
    }
  }

  return { play, stop };
}
