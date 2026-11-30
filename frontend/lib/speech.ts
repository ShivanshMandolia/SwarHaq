"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Guidance, Language, LocalizedText } from "./guidance";
import {
  createSpeechPlayer,
  speechRates,
  type PlaybackFailure,
  type PlaybackState,
  type SpeechProvider,
  type SpeechRate,
} from "./speech-engine";
import { browserSpeechProvider } from "./browser-speech";

const enabled: LocalizedText = {
  en: "Spoken guidance is on. Use the command field or choose a section in the menu.",
  hi: "बोलकर मार्गदर्शन चालू है। कमांड बॉक्स या मेन्यू से कोई हिस्सा चुनें।",
};

type Diagnostic = { id: number; language: Language; detail: boolean; state: PlaybackState };

export function useSpeechGuidance(
  actorId?: string,
  diagnosticsEnabled = false,
  createProvider: () => SpeechProvider | null = browserSpeechProvider,
) {
  const [language, setLanguage] = useState<Language>("en");
  const [rate, setRate] = useState<SpeechRate>(1);
  const [muted, setMuted] = useState(true);
  const [available, setAvailable] = useState({ en: false, hi: false });
  const [failure, setFailure] = useState<PlaybackFailure | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [diagnostics, setDiagnostics] = useState<Diagnostic[]>([]);
  const speechActive = useRef(false);
  const voiceTurnCue = useRef(false);
  const diagnosticsOn = useRef(false);
  const sequence = useRef(0);
  diagnosticsOn.current = diagnosticsEnabled;
  const [message, setMessage] = useState<{
    guidance: Guidance;
    error: boolean;
  } | null>(null);
  const latest = useRef<Guidance | null>(null);
  const player = useRef<ReturnType<typeof createSpeechPlayer> | null>(null);
  const interrupted = useRef(false);
  const settings = useRef({
    language: "en" as Language,
    rate: 1 as SpeechRate,
    muted: true,
  });

  const stop = useCallback(() => player.current?.stop(), []);

  const clear = useCallback(() => {
    stop();
    setFailure(null);
    latest.current = null;
    setMessage(null);
  }, [stop]);

  useEffect(() => {
    const provider = createProvider();
    if (!provider) {
      setAvailable({ en: false, hi: false });
      return;
    }
    player.current = createSpeechPlayer(provider, setFailure, (active) => {
      speechActive.current = active;
      setSpeaking(active);
    });
    const updateVoices = () =>
      setAvailable({
        en: provider.hasVoice("en", false),
        hi: provider.hasVoice("hi", false),
      });
    const unsubscribe = provider.onAvailabilityChange(updateVoices);
    updateVoices();
    return () => {
      unsubscribe();
      stop();
      player.current = null;
    };
  }, [createProvider, stop]);

  useEffect(() => {
    clear();
    const savedLanguage =
      actorId && localStorage.getItem(`swarhaq-language-${actorId}`);
    const savedRate =
      actorId && localStorage.getItem(`swarhaq-speech-rate-${actorId}`);
    const preferred = savedLanguage === "hi" ? "hi" : "en";
    const preferredRate =
      speechRates.find((option) => String(option) === savedRate) ?? 1;
    settings.current = {
      language: preferred,
      rate: preferredRate,
      muted: true,
    };
    setLanguage(preferred);
    setRate(preferredRate);
    setMuted(true);
    setDiagnostics([]);
    voiceTurnCue.current = false;
    interrupted.current = false;
  }, [actorId, clear]);

  const play = useCallback((guidance: Guidance, privateDetails = false, suppressed = false) => {
    const { language, rate, muted } = settings.current;
    const id = ++sequence.current;
    function report(state: PlaybackState) {
      if (!diagnosticsOn.current) return;
      setDiagnostics((entries) => [...entries.slice(-59), { id, language, detail: privateDetails, state }]);
    }
    report("submitted");
    if (muted) report("muted");
    else if (suppressed) report("suppressed");
    else if (!player.current) report("voice unavailable");
    else {
      const source = privateDetails ? guidance.details : guidance.text;
      const suffix = language === "hi" ? " अब आपकी बारी है।" : " Your turn now.";
      const playback = voiceTurnCue.current && source
        ? { ...guidance, [privateDetails ? "details" : "text"]: { ...source, [language]: source[language] + suffix } }
        : guidance;
      void player.current.play(playback, language, rate, privateDetails, report);
    }
  }, []);

  const announce = useCallback(
    (guidance: Guidance, error = false) => {
      latest.current = guidance;
      setMessage({ guidance, error });
      play(guidance, false, interrupted.current);
    },
    [play],
  );

  function interrupt() {
    interrupted.current = true;
    stop();
  }

  function allowNext() {
    interrupted.current = false;
    stop();
  }

  function changeLanguage(value: Language) {
    stop();
    setFailure(null);
    settings.current.language = value;
    setLanguage(value);
    if (actorId) localStorage.setItem(`swarhaq-language-${actorId}`, value);
  }

  function changeRate(value: SpeechRate) {
    stop();
    setFailure(null);
    settings.current.rate = value;
    setRate(value);
    if (actorId)
      localStorage.setItem(`swarhaq-speech-rate-${actorId}`, String(value));
  }

  function setVoiceMuted(value: boolean, prompt?: Guidance) {
    if (settings.current.muted === value && !prompt) return;
    settings.current.muted = value;
    setMuted(value);
    if (value) stop();
    else {
      interrupted.current = false;
      if (prompt) announce(prompt);
      else play(latest.current ?? { text: enabled });
    }
  }

  function replay() {
    if (!latest.current) return false;
    play(latest.current);
    return true;
  }

  function readLatestDetails() {
    if (!latest.current?.details) return false;
    play(latest.current, true);
    return true;
  }

  return {
    language,
    rate,
    muted,
    message,
    failure,
    speaking,
    isActive: () => speechActive.current,
    setTurnCue: (enabled: boolean) => { voiceTurnCue.current = enabled; },
    diagnostics,
    hasVoice: available[language],
    changeLanguage,
    changeRate,
    setVoiceMuted,
    toggleMute: () => setVoiceMuted(!settings.current.muted),
    interrupt,
    allowNext,
    announce,
    replay,
    readLatestDetails,
    clear,
    readDetails: (guidance: Guidance) => play(guidance, true),
  };
}

export type SpeechGuidance = ReturnType<typeof useSpeechGuidance>;
