"use client";

import { RotateCcw, Square, Volume2, VolumeX } from "lucide-react";
import { Button } from "./ui/button";
import type { SpeechGuidance } from "@/lib/speech";
import { speechRates, type SpeechRate } from "@/lib/speech-engine";

const speedLabels = {
  en: { 0.75: "Slow", 1: "Normal", 1.25: "Fast" },
  hi: { 0.75: "धीमी", 1: "सामान्य", 1.25: "तेज़" },
};

export function SpeechMessage({
  speech,
  detailsInDraft,
  message = speech.message,
}: {
  speech: SpeechGuidance;
  detailsInDraft?: boolean;
  message?: SpeechGuidance["message"];
}) {
  if (!message) return null;
  const { guidance, error } = message;
  const { language } = speech;
  return (
    <div className={error ? "error" : "workflow-message"} lang={language}>
      <div role={error ? "alert" : "status"}>{guidance.text[language]}</div>
      {!detailsInDraft && guidance.details && (
        <div className="speech-details">
          <p>{guidance.details[language]}</p>
          <Button
            variant="outline"
            disabled={speech.muted}
            onClick={() => speech.readDetails(guidance)}
          >
            <Volume2 size={16} />
            {language === "hi" ? "विवरण सुनें" : "Read details aloud"}
          </Button>
        </div>
      )}
    </div>
  );
}

export function SpeechControls({ speech, languagePreference, onLanguage }: {
  speech: SpeechGuidance;
  languagePreference: "auto" | "hi" | "en";
  onLanguage: (language: "auto" | "hi" | "en") => void;
}) {
  const hi = speech.language === "hi";
  const source = speech.playback?.source === "built-in"
    ? (hi ? "बिल्ट-इन आवाज़" : "Built-in voice")
    : (hi ? "ब्राउज़र की आवाज़" : "Browser voice");
  const playback = speech.playback?.source &&
    (speech.playback.state === "started"
      ? (hi ? `${source} बोल रही है।` : `${source} is speaking.`)
      : speech.playback.state === "completed"
        ? (hi ? `${source} ने जवाब पूरा किया।` : `${source} finished playback.`)
        : null);
  const fallback =
    speech.failure === "blocked"
      ? hi
        ? "ब्राउज़र ने ऑडियो रोक दिया है। आवाज़ जाँचें दबाएं।"
        : "The browser blocked audio playback. Select Test voice."
      : speech.failure === "privateVoice"
      ? hi
        ? "निजी विवरण पढ़ने के लिए डिवाइस पर हिंदी आवाज़ चाहिए। विवरण स्क्रीन पर पढ़ें।"
        : "Private details need a local English voice. Read the details on screen."
      : speech.failure === "playback"
        ? hi
          ? "आवाज़ नहीं चल सकी। आवाज़ जाँचें दबाएं या स्क्रीन पर संदेश पढ़ें।"
          : "Playback failed. Select Test voice or read the on-screen reply."
        : !speech.hasVoice
          ? hi
            ? "इस ब्राउज़र में हिंदी ऑडियो उपलब्ध नहीं है। मार्गदर्शन स्क्रीन पर पढ़ें।"
            : "English audio is unavailable in this browser. Read the on-screen guidance."
          : null;
  return (
    <div className="speech-settings" lang={speech.language}>
      <div
        className="speech-controls"
        role="group"
        aria-label={hi ? "बोलकर मार्गदर्शन" : "Spoken guidance"}
      >
        <label htmlFor="speech-language">{hi ? "भाषा" : "Language"}</label>
        <select
          id="speech-language"
          value={languagePreference}
          onChange={(event) => {
            const value = event.target.value;
            if (value === "auto" || value === "hi" || value === "en") onLanguage(value);
          }}
        >
          <option value="auto">{hi ? "अपने आप" : "Automatic"}</option>
          <option value="en" lang="en">
            English
          </option>
          <option value="hi" lang="hi">
            हिन्दी
          </option>
        </select>
        <label htmlFor="speech-speed">
          {hi ? "आवाज़ की गति" : "Speech speed"}
        </label>
        <select
          id="speech-speed"
          value={speech.rate}
          onChange={(event) =>
            speech.changeRate(Number(event.target.value) as SpeechRate)
          }
        >
          {speechRates.map((rate) => (
            <option key={rate} value={rate}>
              {speedLabels[speech.language][rate]} ({rate}×)
            </option>
          ))}
        </select>
        <Button
          variant="outline"
          className="speech-button"
          onClick={speech.testVoice}
        >
          {hi ? "आवाज़ जाँचें" : "Test voice"}
        </Button>
        <Button
          variant="outline"
          className="speech-button"
          onClick={speech.toggleMute}
        >
          {speech.muted ? <VolumeX size={16} /> : <Volume2 size={16} />}
          {speech.muted
            ? hi
              ? "आवाज़ चालू करें"
              : "Turn voice on"
            : hi
              ? "आवाज़ बंद करें"
              : "Mute"}
        </Button>
        <Button
          variant="outline"
          className="speech-button"
          disabled={speech.muted || !speech.message}
          onClick={speech.replay}
        >
          <RotateCcw size={15} />
          {hi ? "फिर सुनें" : "Replay"}
        </Button>
        <Button
          variant="outline"
          className="speech-button"
          disabled={speech.muted}
          onClick={() => speech.interrupt()}
        >
          <Square size={13} />
          {hi ? "रोकें" : "Stop"}
        </Button>
      </div>
      <details className="voice-options">
        <summary>{hi ? "आवाज़ के विकल्प" : "Voice options"}</summary>
        <div className="speech-controls">
          <label htmlFor="speech-source">{hi ? "आवाज़ का स्रोत" : "Voice source"}</label>
          <select id="speech-source" value={speech.preferBuiltIn ? "built-in" : "auto"}
            onChange={(event) => speech.changeSource(event.target.value === "built-in")}>
            <option value="auto">{hi ? "ब्राउज़र, फिर बिल्ट-इन" : "Browser, then built-in"}</option>
            <option value="built-in">{hi ? "बिल्ट-इन आवाज़" : "Built-in voice"}</option>
          </select>
          <label>
            <input type="checkbox" checked={speech.autoDetails}
              onChange={(event) => speech.changeAutoDetails(event.target.checked)} />
            {" "}{hi ? "इस सत्र में निजी विवरण भी बोलें" : "Speak private details aloud in this session"}
          </label>
        </div>
      </details>
      {fallback && (
        <p className="speech-fallback" role="status">
          {fallback}
        </p>
      )}
      {!fallback && playback && <p className="speech-fallback" role="status">{playback}</p>}
    </div>
  );
}
