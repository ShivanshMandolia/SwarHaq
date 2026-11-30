import type { SpeechProvider } from "./speech-engine";

export function withSpeechFallback(primary: SpeechProvider | null, builtIn: SpeechProvider | null): SpeechProvider | null {
  if (!primary) return builtIn;
  if (!builtIn) return primary;
  return {
    hasVoice: (language, localOnly) => primary.hasVoice(language, localOnly) || builtIn.hasVoice(language, localOnly),
    onAvailabilityChange: (listener) => primary.onAvailabilityChange(listener),
    prepare: () => builtIn.prepare?.(),
    close: () => builtIn.close?.(),
    async speak(request, signal, onStart) {
      if (signal.aborted) return;
      const available = builtIn.hasVoice(request.language, request.localOnly);
      if (!(request.preferBuiltIn && available) && primary.hasVoice(request.language, request.localOnly)) {
        let started = false;
        try {
          await primary.speak(request, signal, (source) => {
            started = true;
            onStart(source);
          });
          return;
        } catch (error) {
          // Restarting a half-spoken reply sounds like an echo in a second voice.
          if (started || !available || signal.aborted) throw error;
        }
      }
      if (!signal.aborted) await builtIn.speak(request, signal, onStart);
    },
  };
}
