import type { Guidance, Language } from "./guidance";

export const speechRates = [0.75, 1, 1.25] as const;
export type SpeechRate = (typeof speechRates)[number];
export type PlaybackFailure = "playback" | "privateVoice" | "blocked";
export type VoiceSource = "browser" | "built-in";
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
  preferBuiltIn?: boolean;
};

export interface SpeechProvider {
  hasVoice(language: Language, localOnly: boolean): boolean;
  onAvailabilityChange(listener: () => void): () => void;
  prepare?(): void;
  close?(): void;
  speak(request: SpeechRequest, signal: AbortSignal, onStart: (source?: VoiceSource) => void): Promise<void>;
}

export function createSpeechPlayer(
  provider: SpeechProvider,
  reportFailure: (failure: PlaybackFailure | null) => void,
  setActive: (active: boolean) => void = () => {},
) {
  let active: { controller: AbortController; stopped: (reason: string) => void } | null = null;

  function stop(reason = "stopped") {
    const previous = active;
    active = null;
    if (previous) {
      previous.controller.abort();
      previous.stopped(reason);
      setActive(false);
    }
  }

  async function play(
    guidance: Guidance,
    language: Language,
    rate: SpeechRate,
    privateDetails = false,
    report: (state: PlaybackState, source?: VoiceSource, reason?: string) => void = () => {},
    preferBuiltIn = false,
    localOnly = privateDetails,
  ) {
    stop("replaced by another reply");
    reportFailure(null);
    const text = (privateDetails ? guidance.details : guidance.text)?.[
      language
    ];
    if (!text) return;
    if (!provider.hasVoice(language, localOnly)) {
      if (privateDetails) reportFailure("privateVoice");
      report("voice unavailable");
      return;
    }
    const controller = new AbortController();
    active = { controller, stopped: (reason) => report("stopped", undefined, reason) };
    setActive(true);
    try {
      await provider.speak(
        { text, language, rate, localOnly, ...(preferBuiltIn && { preferBuiltIn }) },
        controller.signal,
        (source) => {
          if (active?.controller === controller) report("started", source);
        },
      );
      if (active?.controller === controller) report("completed");
    } catch (error) {
      if (!controller.signal.aborted) {
        reportFailure(error instanceof Error && error.name === "NotAllowedError" ? "blocked" : "playback");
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
