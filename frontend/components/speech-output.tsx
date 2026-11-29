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

export function SpeechControls({ speech }: { speech: SpeechGuidance }) {
  const hi = speech.language === "hi";
  const fallback =
    speech.failure === "privateVoice"
      ? hi
        ? "निजी विवरण पढ़ने के लिए डिवाइस पर हिंदी आवाज़ चाहिए। विवरण स्क्रीन पर पढ़ें।"
        : "Private details need a local English voice. Read the details on screen."
      : speech.failure === "playback"
        ? hi
          ? "आवाज़ नहीं चल सकी। स्क्रीन पर संदेश पढ़ें या फिर सुनें दबाएं।"
          : "Playback failed. Read the on-screen guidance or try Replay."
        : !speech.hasVoice
          ? hi
            ? "ब्राउज़र में हिंदी आवाज़ उपलब्ध नहीं है। मार्गदर्शन स्क्रीन पर पढ़ें।"
            : "This browser has no English voice available. Read the guidance on screen."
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
          value={speech.language}
          onChange={(event) =>
            speech.changeLanguage(event.target.value === "hi" ? "hi" : "en")
          }
        >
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
          onClick={speech.interrupt}
        >
          <Square size={13} />
          {hi ? "रोकें" : "Stop"}
        </Button>
      </div>
      {fallback && (
        <p className="speech-fallback" role="status">
          {fallback}
        </p>
      )}
    </div>
  );
}
