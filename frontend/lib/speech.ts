"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Guidance, Language, LocalizedText } from "./guidance";
import { normalizeForSpeech } from "./speech-normalize";
import {
  createSpeechPlayer,
  speechRates,
  type PlaybackFailure,
  type PlaybackState,
  type SpeechProvider,
  type SpeechRate,
  type VoiceSource,
} from "./speech-engine";
import { browserSpeechProvider } from "./browser-speech";
import { builtInSpeechProvider } from "./built-in-speech";
import { withSpeechFallback } from "./speech-fallback";

const enabled: LocalizedText = {
  en: "Spoken guidance is on. Use the command field or choose a section in the menu.",
  hi: "बोलकर मार्गदर्शन चालू है। कमांड बॉक्स या मेन्यू से कोई हिस्सा चुनें।",
};
const offerApprovalReadback: LocalizedText = {
  en: "Before confirming by voice, say ‘read details aloud’ to hear the proposal. Then say ‘go ahead’. You can also review it on screen and select Confirm.",
  hi: "बोलकर पुष्टि करने से पहले ‘विवरण सुनाओ’ कहिए। सुनने के बाद ‘इसको कर दो’ कहिए। आप स्क्रीन पर देखकर पुष्टि का बटन भी दबा सकते हैं।",
};
const askAfterReadback: LocalizedText = {
  en: "If these details are right, say ‘go ahead’ to confirm.",
  hi: "अगर विवरण सही है, तो पुष्टि करने के लिए ‘इसको कर दो’ कहिए।",
};

type Diagnostic = { id: number; language: Language; detail: boolean; state: PlaybackState; reason?: string };
type Playback = { state: PlaybackState; source?: VoiceSource };

function speechProvider() {
  return withSpeechFallback(browserSpeechProvider(), builtInSpeechProvider());
}

const testMessage: Guidance = { text: {
  en: "You can hear SwarHaq in English. I will speak the next reply in English.",
  hi: "आप स्वर हक़ की आवाज़ हिंदी में सुन रहे हैं। अगला जवाब भी हिंदी में होगा।",
} };

export function useSpeechGuidance(
  actorId?: string,
  diagnosticsEnabled = false,
  createProvider: () => SpeechProvider | null = speechProvider,
) {
  const privateReadback = useRef<Guidance | null>(null);
  const [language, setLanguage] = useState<Language>("en");
  const [rate, setRate] = useState<SpeechRate>(1);
  const [muted, setMuted] = useState(true);
  const [available, setAvailable] = useState({ en: false, hi: false });
  const [failure, setFailure] = useState<PlaybackFailure | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [preferBuiltIn, setPreferBuiltIn] = useState(false);
  const [autoDetails, setAutoDetails] = useState(false);
  const [playback, setPlayback] = useState<Playback | null>(null);
  const [diagnostics, setDiagnostics] = useState<Diagnostic[]>([]);
  const speechActive = useRef(false);
  const beforePlayback = useRef<(() => void) | null>(null);
  const latestRequiresReadback = useRef(false);
  const offeredReadback = useRef(false);
  const voiceTurnCue = useRef(false);
  const voicePreferenceSet = useRef(false);
  const diagnosticsOn = useRef(false);
  const sequence = useRef(0);
  diagnosticsOn.current = diagnosticsEnabled;
  const [message, setMessage] = useState<{
    guidance: Guidance;
    error: boolean;
  } | null>(null);
  const latest = useRef<Guidance | null>(null);
  const latestDisplay = useRef<Guidance | null>(null);
  const player = useRef<ReturnType<typeof createSpeechPlayer> | null>(null);
  const providerRef = useRef<SpeechProvider | null>(null);
  const providerFactory = useRef(createProvider);
  const interrupted = useRef(false);
  const settings = useRef({
    language: "en" as Language,
    rate: 1 as SpeechRate,
    muted: true,
    preferBuiltIn: false,
    autoDetails: false,
  });

  const stop = useCallback((reason: string) => player.current?.stop(reason), []);

  const clear = useCallback(() => {
    stop("cleared session or screen");
    setFailure(null);
    latest.current = null;
    latestDisplay.current = null;
    latestRequiresReadback.current = false;
    privateReadback.current = null;
    setMessage(null);
    setPlayback(null);
  }, [stop]);

  useEffect(() => {
    const provider = providerRef.current ?? providerFactory.current();
    if (!provider) return;
    providerRef.current = provider;
    player.current ??= createSpeechPlayer(provider, setFailure, (active) => {
      if (active) beforePlayback.current?.();
      speechActive.current = active;
      setSpeaking(active);
    });
    const updateVoices = () => {
      const voices = {
        en: provider.hasVoice("en", false),
        hi: provider.hasVoice("hi", false),
      };
      setAvailable((previous) => previous.en === voices.en && previous.hi === voices.hi ? previous : voices);
    };
    const unsubscribe = provider.onAvailabilityChange(updateVoices);
    const pageHide = (event: PageTransitionEvent) => {
      stop("page hidden");
      if (!event.persisted) provider.close?.();
    };
    window.addEventListener("pagehide", pageHide);
    updateVoices();
    return () => {
      unsubscribe();
      window.removeEventListener("pagehide", pageHide);
      // Reattaching this UI effect must not stop a live utterance.
    };
  }, [stop]);

  useEffect(() => {
    clear();
    const savedLanguage =
      actorId && localStorage.getItem(`swarhaq-language-${actorId}`);
    const savedRate =
      actorId && localStorage.getItem(`swarhaq-speech-rate-${actorId}`);
    const preferred = savedLanguage === "hi" ? "hi" : "en";
    const builtIn = Boolean(actorId && localStorage.getItem(`swarhaq-built-in-voice-${actorId}`) === "yes");
    const preferredRate =
      speechRates.find((option) => String(option) === savedRate) ?? 1;
    settings.current = {
      language: preferred,
      rate: preferredRate,
      muted: true,
      preferBuiltIn: builtIn,
      autoDetails: false,
    };
    setLanguage(preferred);
    setRate(preferredRate);
    setMuted(true);
    setPreferBuiltIn(builtIn);
    setAutoDetails(false);
    setDiagnostics([]);
    voiceTurnCue.current = false;
    voicePreferenceSet.current = false;
    offeredReadback.current = false;
    interrupted.current = false;
  }, [actorId, clear]);

  const play = useCallback((guidance: Guidance, privateDetails = false, suppressed = false, approval: Guidance | null = null) => {
    const { language, rate, muted, preferBuiltIn } = settings.current;
    const id = ++sequence.current;
    function report(state: PlaybackState, source?: VoiceSource, reason?: string) {
      if (sequence.current === id) {
        if (approval && state === "completed" && approval === latest.current) privateReadback.current = approval;
        setPlayback((previous) => ({
          state,
          source: state === "submitted" ? undefined : source ?? previous?.source,
        }));
      }
      if (!diagnosticsOn.current) return;
      setDiagnostics((entries) => [...entries.slice(-59), { id, language, detail: privateDetails, state, reason }]);
    }
    report("submitted");
    if (muted) report("muted");
    else if (suppressed) report("suppressed");
    else if (!player.current) report("voice unavailable");
    else {
      const source = privateDetails ? guidance.details : guidance.text;
      const suffix = language === "hi" ? " अब आपकी बारी है।" : " Your turn now.";
      const spoken = language === "hi"
        ? source?.[language].replace(/[?？]+/g, "।").replace(/:\s+/g, "। ")
        : source?.[language];
      const playback = source && spoken
        ? { ...guidance, [privateDetails ? "details" : "text"]: {
          ...source, [language]: normalizeForSpeech(spoken, language) + (voiceTurnCue.current ? suffix : ""),
        } }
        : guidance;
      // Prefer the same local voice for public replies and private readbacks.
      void player.current.play(playback, language, rate, privateDetails, report, preferBuiltIn, true);
    }
  }, []);

  const playDetails = useCallback((guidance: Guidance, suppressed = false) => {
    const approval = latestRequiresReadback.current &&
      (guidance === latest.current || guidance === latestDisplay.current) ? latest.current : null;
    const details = guidance.details;
    if (approval && details) {
      const en = `${details.en} ${askAfterReadback.en}`;
      const hi = `${details.hi} ${askAfterReadback.hi}`;
      play({ ...guidance, details: { en, hi } }, true, suppressed, approval);
    } else {
      play(guidance, true, suppressed);
    }
  }, [play]);

  const playReply = useCallback((guidance: Guidance, suppressed = false) => {
    const { autoDetails, language } = settings.current;
    const details = guidance.details;
    if (autoDetails && details?.[language] && providerRef.current?.hasVoice(language, true)) {
      playDetails(guidance, suppressed);
      return;
    }
    if (details?.[language] && latestRequiresReadback.current && !autoDetails) {
      play({ text: offerApprovalReadback }, false, suppressed);
      return;
    }
    if (details?.[language] && !autoDetails && !settings.current.muted && !suppressed && !offeredReadback.current) {
      offeredReadback.current = true;
      play({
        ...guidance,
        text: {
          en: guidance.text.en + " If it’s safe to say the details aloud, you can ask me to read them or enable private replies for this session.",
          hi: guidance.text.hi + " अगर निजी जानकारी बोलना ठीक है, तो मुझसे विवरण सुनाने को कहिए या इस सत्र में निजी जवाब चालू कीजिए।",
        },
      });
      return;
    }
    play(guidance, false, suppressed);
  }, [play, playDetails]);

  const announce = useCallback((guidance: Guidance, error = false, display = guidance, requiresReadback = false) => {
    privateReadback.current = null;
    latest.current = guidance;
    latestDisplay.current = display;
    latestRequiresReadback.current = requiresReadback;
    setMessage({ guidance: display, error });
    playReply(guidance, interrupted.current);
  }, [playReply]);

  function interrupt(reason = "Stop pressed") {
    interrupted.current = true;
    stop(reason);
  }

  function allowNext() {
    interrupted.current = false;
    stop("another action began");
  }

  function changeLanguage(value: Language, persist = true) {
    stop("language changed");
    setFailure(null);
    settings.current.language = value;
    setLanguage(value);
    if (actorId && persist) localStorage.setItem(`swarhaq-language-${actorId}`, value);
  }

  function changeRate(value: SpeechRate) {
    stop("speech speed changed");
    setFailure(null);
    settings.current.rate = value;
    setRate(value);
    if (actorId)
      localStorage.setItem(`swarhaq-speech-rate-${actorId}`, String(value));
  }

  function setVoiceMuted(value: boolean, prompt?: Guidance, requiresReadback = false) {
    voicePreferenceSet.current = true;
    if (settings.current.muted === value && !prompt) return;
    settings.current.muted = value;
    setMuted(value);
    if (value) stop("audio muted");
    else {
      providerRef.current?.prepare?.();
      interrupted.current = false;
      if (prompt) announce(prompt, false, prompt, requiresReadback);
      else playReply(latest.current ?? { text: enabled });
    }
  }

  function prepareForTurn() {
    if (voicePreferenceSet.current) return;
    voicePreferenceSet.current = true;
    settings.current.muted = false;
    providerRef.current?.prepare?.();
    setMuted(false);
  }

  function replay() {
    if (!latest.current) return false;
    playReply(latest.current);
    return true;
  }

  function testVoice() {
    voicePreferenceSet.current = true;
    providerRef.current?.prepare?.();
    interrupted.current = false;
    settings.current.muted = false;
    setMuted(false);
    play(testMessage);
  }

  function changeSource(useBuiltIn: boolean) {
    stop("voice source changed");
    setFailure(null);
    settings.current.preferBuiltIn = useBuiltIn;
    setPreferBuiltIn(useBuiltIn);
    if (actorId) localStorage.setItem(`swarhaq-built-in-voice-${actorId}`, useBuiltIn ? "yes" : "no");
    if (!settings.current.muted) providerRef.current?.prepare?.();
  }

  function changeAutoDetails(value: boolean, stopCurrent = true) {
    settings.current.autoDetails = value;
    setAutoDetails(value);
    if (!value && stopCurrent) stop("private readback turned off");
    if (value && latestRequiresReadback.current && latest.current && !settings.current.muted)
      playDetails(latest.current);
  }

  function readLatestDetails() {
    if (!latest.current?.details) return false;
    playDetails(latest.current);
    return true;
  }

  return {
    language,
    rate,
    muted,
    message,
    failure,
    playback,
    preferBuiltIn,
    autoDetails,
    speaking,
    isActive: () => speechActive.current,
    setBeforePlayback: (pause: (() => void) | null) => { beforePlayback.current = pause; },
    heardReview: (guidance: Guidance | null) => guidance !== null && privateReadback.current === guidance,
    setTurnCue: (enabled: boolean) => { voiceTurnCue.current = enabled; },
    diagnostics,
    hasVoice: available[language],
    changeLanguage,
    changeRate,
    changeSource,
    changeAutoDetails,
    testVoice,
    setVoiceMuted,
    prepareForTurn,
    toggleMute: () => setVoiceMuted(!settings.current.muted),
    interrupt,
    allowNext,
    announce,
    replay,
    readLatestDetails,
    clear,
    readDetails: playDetails,
  };
}

export type SpeechGuidance = ReturnType<typeof useSpeechGuidance>;
