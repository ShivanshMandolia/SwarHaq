"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Guidance, Language, LocalizedText } from "./guidance";
import {
  createSpeechPlayer,
  selectVoice,
  type PlaybackFailure,
} from "./speech-engine";

const enabled: LocalizedText = {
  en: "Spoken guidance is on. Use the command field or choose a section in the menu.",
  hi: "बोलकर मार्गदर्शन चालू है। कमांड बॉक्स या मेन्यू से कोई हिस्सा चुनें।",
};

export function useSpeechGuidance(actorId?: string) {
  const [language, setLanguage] = useState<Language>("en");
  const [muted, setMuted] = useState(true);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [failure, setFailure] = useState<PlaybackFailure | null>(null);
  const [message, setMessage] = useState<{
    guidance: Guidance;
    error: boolean;
  } | null>(null);
  const latest = useRef<Guidance | null>(null);
  const player = useRef<ReturnType<typeof createSpeechPlayer> | null>(null);
  const interrupted = useRef(false);
  const settings = useRef({ language: "en" as Language, muted: true });

  const stop = useCallback(() => player.current?.stop(), []);

  const clear = useCallback(() => {
    stop();
    setFailure(null);
    latest.current = null;
    setMessage(null);
  }, [stop]);

  useEffect(() => {
    if (
      !("speechSynthesis" in window) ||
      !("SpeechSynthesisUtterance" in window)
    )
      return;
    const synth = window.speechSynthesis;
    player.current = createSpeechPlayer(
      synth,
      (text) => new SpeechSynthesisUtterance(text),
      setFailure,
    );
    const updateVoices = () => setVoices(synth.getVoices());
    updateVoices();
    synth.addEventListener("voiceschanged", updateVoices);
    return () => {
      synth.removeEventListener("voiceschanged", updateVoices);
      stop();
      player.current = null;
    };
  }, [stop]);

  useEffect(() => {
    clear();
    const savedLanguage =
      actorId && localStorage.getItem(`swarhaq-language-${actorId}`);
    const preferred = savedLanguage === "hi" ? "hi" : "en";
    settings.current = { language: preferred, muted: true };
    setLanguage(preferred);
    setMuted(true);
    interrupted.current = false;
  }, [actorId, clear]);

  const play = useCallback((guidance: Guidance, privateDetails = false) => {
    const { language, muted } = settings.current;
    if (!muted) player.current?.play(guidance, language, privateDetails);
  }, []);

  const announce = useCallback(
    (guidance: Guidance, error = false) => {
      latest.current = guidance;
      setMessage({ guidance, error });
      if (!interrupted.current) play(guidance);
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

  function toggleMute() {
    const value = !settings.current.muted;
    settings.current.muted = value;
    setMuted(value);
    if (value) stop();
    else {
      interrupted.current = false;
      play(latest.current ?? { text: enabled });
    }
  }

  function replay() {
    if (latest.current) play(latest.current);
  }

  return {
    language,
    muted,
    message,
    failure,
    hasVoice: Boolean(selectVoice(voices, language)),
    changeLanguage,
    toggleMute,
    interrupt,
    allowNext,
    announce,
    replay,
    clear,
    readDetails: (guidance: Guidance) => play(guidance, true),
  };
}

export type SpeechGuidance = ReturnType<typeof useSpeechGuidance>;
