import type { Espeak } from "@spelling-creator/spellophone/browser";
import type { SpeechProvider } from "./speech-engine";

const voices = { en: "en-gb", hi: "hi" };
const browserModule = "/speech-assets/dist/browser.js";

export function builtInSpeechProvider(): SpeechProvider | null {
  if (!window.AudioContext || !window.WebAssembly || !window.DecompressionStream) return null;

  let context: AudioContext | undefined;
  let engine: Promise<Espeak> | undefined;
  const output = () => context ??= new AudioContext();

  function load() {
    const loadModule = () => import(/* webpackIgnore: true */ browserModule) as Promise<typeof import("@spelling-creator/spellophone/browser")>;
    engine ??= loadModule()
      .then(({ createEspeak }) => createEspeak({ dataUrl: "/speech-assets/", languages: ["en", "hi"] }))
      .catch((error) => {
        engine = undefined;
        throw error;
      });
    return engine;
  }

  return {
    hasVoice: (language) => language === "en" || language === "hi",
    onAvailabilityChange: () => () => {},
    prepare() {
      // Request audio permission during the actual user gesture, before loading data.
      try {
        void output().resume().catch(() => {});
        void load().catch(() => {});
      } catch {
        // Playback reports browser restrictions if preparation did not succeed.
      }
    },
    close() {
      if (context && context.state !== "closed") void context.close().catch(() => {});
    },
    async speak({ language, text, rate }, signal, onStart) {
      if (signal.aborted) return;
      const audio = output();
      if (audio.state !== "running") {
        await new Promise<void>((resolve, reject) => {
          const timer = setTimeout(() => reject(new DOMException("Click Test voice to enable audio", "NotAllowedError")), 1600);
          void audio.resume().then(resolve, reject).finally(() => clearTimeout(timer));
        });
      }
      const synthesizer = await load();
      if (signal.aborted) return;
      const { samples, sampleRate } = synthesizer.synthesize(text, { voice: voices[language] });
      if (!samples.length) throw new Error("Speech did not produce audio");
      const buffer = audio.createBuffer(1, samples.length, sampleRate);
      const channel = buffer.getChannelData(0);
      for (let i = 0; i < samples.length; i++) channel[i] = samples[i] / 32768;
      const source = audio.createBufferSource();
      source.buffer = buffer;
      source.playbackRate.value = rate;
      source.connect(audio.destination);
      await new Promise<void>((resolve, reject) => {
        function cleanup() {
          signal.removeEventListener("abort", stop);
          source.onended = null;
          source.disconnect();
        }
        function finish() {
          cleanup();
          resolve();
        }
        function stop() {
          source.stop();
          finish();
        }
        source.onended = finish;
        signal.addEventListener("abort", stop, { once: true });
        try {
          source.start();
          onStart("built-in");
        } catch (error) {
          cleanup();
          reject(error);
        }
      });
    },
  };
}
