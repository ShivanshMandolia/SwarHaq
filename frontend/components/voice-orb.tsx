import { Mic } from "lucide-react";

export function VoiceOrb({ state = "idle" }: { state?: string }) {
  return (
    <div className="voice-orb" data-state={state} aria-hidden="true">
      <span className="voice-orb-core"><Mic size={44} strokeWidth={1.6} /></span>
    </div>
  );
}
