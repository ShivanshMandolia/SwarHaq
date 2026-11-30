"use client";

import { useEffect, useRef, useState } from "react";
import type { Language } from "./guidance";

export type AudioState = "idle" | "listening" | "processing" | "speaking" | "paused" | "error" | "ended";
type RecognitionEvent = { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> };
interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onstart: (() => void) | null;
  onend: (() => void) | null;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  start(): void;
  abort(): void;
}

function speechConstructor() {
  const host = window as Window & {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  };
  return host.SpeechRecognition || host.webkitSpeechRecognition;
}

export function combineFinals(parts: string[]) {
  return parts.reduce((answer, piece) => {
    const add = piece.trim().replace(/\s+/g, " ");
    if (!add) return answer;
    const prior = answer.toLocaleLowerCase();
    const next = add.toLocaleLowerCase();
    if (prior === next || prior.endsWith(` ${next}`)) return answer;
    if (next.startsWith(`${prior} `)) return add;
    return [answer, add].filter(Boolean).join(" ");
  }, "");
}


type SessionOptions = {
  language: Language;
  active: boolean;
  busy: boolean;
  speaking: boolean;
  wantsTurn: () => boolean;
  send: (text: string) => Promise<void>;
  onFailure: (reason: string) => void;
};

export function createLiveVoiceSession(
  Constructor: new () => Recognition,
  current: { current: SessionOptions },
  setStatus: (state: AudioState) => void,
  setInterim: (text: string) => void,
  timers: Pick<Window, "setTimeout" | "clearTimeout">,
) {
  let alive = true;
  let stopped = false;
  let processing = false;
  let recognition: Recognition | null = null;
  let finalTimer: number | undefined;
  let wakeTimer: number | undefined;
  let attempts = 0;
  let finalText = "";
  let last: { text: string; at: number } | undefined;
  let listenStarted = 0;
  let waitingForQuiet = false;

  function stopMic() {
    timers.clearTimeout(finalTimer);
    finalTimer = undefined;
    finalText = "";
    const old = recognition;
    recognition = null;
    old?.abort();
  }

  function fail(reason: string) {
    stopped = true;
    stopMic();
    timers.clearTimeout(wakeTimer);
    setInterim("");
    setStatus("error");
    current.current.onFailure(reason);
  }

  function schedule(delay: number) {
    timers.clearTimeout(wakeTimer);
    wakeTimer = timers.setTimeout(sync, delay);
  }

  async function submit() {
    const text = finalText.trim();
    const now = Date.now();
    if (!alive || stopped || processing || !text || !current.current.wantsTurn()) return;
    if (last?.text === text.toLowerCase() && now - last.at < 2200) {
      finalText = "";
      setInterim("");
      if (!recognition) schedule(300);
      return;
    }
    if (text.length > 2000) {
      fail("long");
      return;
    }
    last = { text: text.toLowerCase(), at: now };
    attempts = 0;
    processing = true;
    stopMic();
    setInterim(text);
    setStatus("processing");
    try {
      await current.current.send(text);
    } finally {
      processing = false;
      if (alive && !stopped) {
        setInterim("");
        schedule(300);
      }
    }
  }

  function sync() {
    if (!alive || stopped || !current.current.active) return;
    const options = current.current;
    if (options.speaking) waitingForQuiet = true;
    if (options.speaking || processing || options.busy || !options.wantsTurn()) {
      stopMic();
      setStatus(options.speaking ? "speaking" : processing || options.busy ? "processing" : "paused");
      // Some speech engines start before React publishes the playback state.
      schedule(350);
      return;
    }
    if (waitingForQuiet) {
      waitingForQuiet = false;
      setStatus("paused");
      schedule(300);
      return;
    }
    if (recognition || finalText) return;
    const mic = new Constructor();
    recognition = mic;
    listenStarted = Date.now();
    mic.lang = options.language === "hi" ? "hi-IN" : "en-IN";
    mic.continuous = true;
    mic.interimResults = true;
    mic.onstart = () => {
      if (recognition === mic) setStatus("listening");
    };
    mic.onresult = ({ resultIndex, results }) => {
      if (recognition !== mic || stopped || !current.current.wantsTurn()) return;
      const parts: string[] = [];
      const partial: string[] = [];
      for (let index = resultIndex; index < results.length; index++) {
        const result = results[index];
        (result.isFinal ? parts : partial).push(result[0].transcript);
      }
      finalText = combineFinals([finalText, ...parts]);
      setInterim(combineFinals([finalText, ...partial]));
      if (finalText) {
        timers.clearTimeout(finalTimer);
        finalTimer = timers.setTimeout(() => { void submit(); }, partial.length ? 1600 : 950);
      }
    };
    mic.onerror = ({ error }) => {
      if (recognition === mic && !["aborted", "no-speech"].includes(error)) fail(error);
    };
    mic.onend = () => {
      if (recognition !== mic || stopped) return;
      recognition = null;
      if (finalText) {
        timers.clearTimeout(finalTimer);
        finalTimer = timers.setTimeout(() => { void submit(); }, 350);
        return;
      }
      if (Date.now() - listenStarted > 10000) attempts = 0;
      else attempts++;
      if (attempts >= 4) fail("restart");
      else schedule(350 * Math.max(1, attempts));
    };
    try {
      mic.start();
    } catch {
      fail("restart");
    }
  }

  function stop() {
    alive = false;
    stopMic();
    timers.clearTimeout(wakeTimer);
  }

  schedule(0);
  return {
    stop, sync,
    pause: () => {
      waitingForQuiet = true;
      stopMic();
    },
  };
}

export function useLiveVoice({
  language, active, busy, speaking, wantsTurn, send, onFailure,
}: SessionOptions) {
  const [status, setStatus] = useState<AudioState>("idle");
  const [interim, setInterim] = useState("");
  const current = useRef({ language, active, busy, speaking, wantsTurn, send, onFailure });
  current.current = { language, active, busy, speaking, wantsTurn, send, onFailure };
  const controller = useRef<ReturnType<typeof createLiveVoiceSession> | null>(null);
  const [available, setAvailable] = useState(false);

  useEffect(() => {
    setAvailable(Boolean(speechConstructor()));
  }, []);

  useEffect(() => {
    if (!active) return;
    const Constructor = speechConstructor();
    if (!Constructor) {
      setStatus("error");
      current.current.onFailure("unsupported");
      return;
    }
    const session = createLiveVoiceSession(Constructor, current, setStatus, setInterim, window);
    controller.current = session;
    return () => {
      session.stop();
      controller.current = null;
    };
  }, [active]);

  useEffect(() => {
    controller.current?.sync();
  }, [speaking, busy]);

  useEffect(() => {
    if (!active) setInterim("");
  }, [active]);

  return {
    available, status: active ? status : status === "idle" ? status : "ended", interim,
    stop: () => controller.current?.stop(),
    pause: () => controller.current?.pause(),
  };
}
