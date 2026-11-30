"use client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  AudioLines,
  Check,
  Send,
  Volume2,
  X,
  LockKeyhole,
  Share2,
} from "lucide-react";
import { Button } from "./ui/button";
import { api, money, type Batch, type User } from "@/lib/api";
import type { Draft, Fields, Workflow } from "@/lib/workflow";
import type { Language, LocalizedText } from "@/lib/guidance";
import { SpeechControls } from "./speech-output";
import { autoSendDelay, isReviewDecision, stripSpokenSend, wisprFlowDesktop } from "@/lib/voice-input";

const fieldCorrections: Record<string, LocalizedText> = {
  batch_id: {
    en: "Enter a valid batch number or leave it blank.",
    hi: "सही बैच नंबर दें या इसे खाली छोड़ दें।",
  },
  contractor_id: {
    en: "Choose a contractor from the list.",
    hi: "सूची से ठेकेदार चुनें।",
  },
  item: { en: "Enter the type of work.", hi: "काम का प्रकार दर्ज करें।" },
  quantity: {
    en: "Enter a whole number of pieces above zero.",
    hi: "पीस की संख्या शून्य से बड़ी पूर्ण संख्या में दें।",
  },
  rate: {
    en: "Enter a rupee rate with at most two decimal places.",
    hi: "दर रुपये में दें। दशमलव के बाद अधिक से अधिक दो अंक दें।",
  },
  due_date: {
    en: "Pick a valid due date.",
    hi: "काम देने की सही तारीख चुनें।",
  },
};

function FieldsForm({
  initial = {},
  onSubmit,
  busy,
  label,
  workflow,
}: {
  initial?: Fields;
  onSubmit: (fields: Fields) => void;
  busy: boolean;
  label: string;
  workflow: Workflow;
}) {
  const [parties, setParties] = useState<{ id: string; name: string }[]>([]),
    [error, setError] = useState("");
  useEffect(() => {
    api<{ id: string; name: string }[]>("/parties")
      .then(setParties)
      .catch((e) => setError(e.message));
  }, []);
  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      rate = String(f.get("rate"));
    if (!/^\d+(\.\d{1,2})?$/.test(rate)) {
      workflow.speech.allowNext();
      workflow.speech.announce({ text: fieldCorrections.rate }, true);
      return;
    }
    const [whole, fraction = ""] = rate.split(".");
    const rate_paise = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
    const fields: Fields = {
      contractor_id: String(f.get("contractor_id")),
      item: String(f.get("item")),
      quantity: Number(f.get("quantity")),
      rate_paise,
      due_date: String(f.get("due_date")),
      material_notes: String(f.get("material_notes")),
      visibility: f.get("visibility") === "shared" ? "shared" : "private",
    };
    const issuedDate = String(f.get("issued_date") || "");
    if (issuedDate || initial.issued_date) fields.issued_date = issuedDate || null;
    if (f.get("batch_id"))
      fields.batch_id = String(f.get("batch_id")).toUpperCase();
    setError("");
    onSubmit(fields);
  }
  return (
    <form
      onSubmit={submit}
      onInvalid={(event) => {
        const field = event.target as HTMLInputElement | HTMLSelectElement;
        const text = fieldCorrections[field.name];
        if (text && event.currentTarget.querySelector(":invalid") === field) {
          workflow.speech.allowNext();
          workflow.speech.announce({ text }, true);
        }
      }}
    >
      <div className="form-grid">
        <label>
          Batch ID <span className="optional">optional</span>
          <input
            name="batch_id"
            maxLength={32}
            pattern="[A-Za-z][A-Za-z0-9-]{1,31}"
            placeholder="Assigned automatically"
            defaultValue={initial.batch_id}
          />
        </label>
        <label>
          Contractor
          <select
            name="contractor_id"
            required
            defaultValue={initial.contractor_id || ""}
          >
            <option value="" disabled>
              Choose a contractor
            </option>
            {parties.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Work type
          <input
            name="item"
            required
            maxLength={120}
            placeholder="e.g. blouse stitching"
            defaultValue={initial.item}
          />
        </label>
        <label>
          Number of pieces
          <input
            name="quantity"
            type="number"
            min={1}
            max={1000000}
            step={1}
            required
            defaultValue={initial.quantity}
          />
        </label>
        <label>
          Rate per piece · ₹
          <input
            name="rate"
            inputMode="decimal"
            required
            pattern="[0-9]+(\.[0-9]{1,2})?"
            placeholder="80.00"
            defaultValue={
              initial.rate_paise !== undefined
                ? `${Math.floor(initial.rate_paise / 100)}.${String(initial.rate_paise % 100).padStart(2, "0")}`
                : ""
            }
          />
        </label>
        <label>
          Issue date <span className="optional">optional</span>
          <input name="issued_date" type="date" defaultValue={initial.issued_date ?? ""} />
        </label>
        <label>
          Due date
          <input
            name="due_date"
            type="date"
            required
            defaultValue={initial.due_date}
          />
        </label>
      </div>
      <label>
        Material notes <span className="optional">optional</span>
        <input
          name="material_notes"
          maxLength={1000}
          placeholder="e.g. cotton pieces and matching thread"
          defaultValue={initial.material_notes}
        />
      </label>
      <label>
        Who can see this record?
        <select
          name="visibility"
          defaultValue={initial.visibility || "private"}
        >
          <option value="private">Only me · private</option>
          <option value="shared">
            Share exact terms with contractor for review
          </option>
        </select>
      </label>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <Button type="submit" disabled={busy}>
        {busy ? "Preparing…" : label}
      </Button>
    </form>
  );
}

export function NewBatch({
  workflow,
  onClose,
}: {
  workflow: Workflow;
  onClose: () => void;
}) {
  return (
    <section className="panel draft-panel" aria-label="New batch form">
      <div className="section-heading">
        <div>
          <span className="eyebrow">NEW WORK RECORD</span>
          <h2>Let’s get the terms clear.</h2>
        </div>
        <Button
          variant="ghost"
          onClick={onClose}
          aria-label="Close new batch form"
        >
          <X size={20} />
        </Button>
      </div>
      <p className="muted">
        Prepare a draft, check the readback, then confirm. No wages are earned
        at this step.
      </p>
      <FieldsForm
        workflow={workflow}
        busy={workflow.busy || !workflow.thread}
        label="Review draft"
        onSubmit={async (fields) => {
          const result = await workflow.mutate("/drafts", {
            fields,
            thread_id: workflow.thread,
          });
          if (result) onClose();
        }}
      />
    </section>
  );
}

export function DraftReview({
  draft,
  workflow,
}: {
  draft: Draft;
  workflow: Workflow;
}) {
  const [editing, setEditing] = useState(false);
  const { speech } = workflow;
  const hi = speech.language === "hi";
  useEffect(() => {
    setEditing(false);
  }, [draft.id, draft.version]);
  if (["committed", "cancelled"].includes(draft.status)) return null;
  return (
    <section
      className="panel draft-panel"
      aria-labelledby="draft-heading"
      lang={speech.language}
    >
      <div className="section-heading">
        <div>
          <span className="eyebrow">
            {hi ? "बैच" : "Batch"} {draft.fields.batch_id} ·{" "}
            {hi ? "संस्करण" : "Version"} {draft.version}
          </span>
          <h2 id="draft-heading">
            {draft.missing.length
              ? hi
                ? "कुछ और जानकारी चाहिए"
                : "A few details to finish"
              : hi
                ? "क्या यह सही है?"
                : "Does this look right?"}
          </h2>
        </div>
        <span className="badge private">
          {draft.fields.visibility === "shared" ? (
            <Share2 size={13} />
          ) : (
            <LockKeyhole size={13} />
          )}{" "}
          {draft.fields.visibility === "shared"
            ? hi
              ? "साझा होगा"
              : "Will be shared"
            : hi
              ? "सिर्फ़ आप"
              : "Only you"}
        </span>
      </div>
      <div className="draft-summary">
        <strong>
          {draft.fields.quantity ?? "—"} {hi ? "पीस" : "pieces"}
        </strong>
        <span>
          ×{" "}
          {draft.fields.rate_paise
            ? money(draft.fields.rate_paise)
            : hi
              ? "दर चाहिए"
              : "rate needed"}
        </span>
        {draft.fields.quantity && draft.fields.rate_paise ? (
          <>
            <strong>{money(draft.potential_paise)}</strong>
            <small>{hi ? "संभावित कमाई" : "potential value"}</small>
          </>
        ) : null}
      </div>
      <p className="readback" lang={speech.language}>
        {(draft.guidance.details ?? draft.guidance.text)[speech.language]}
      </p>
      <div className="action-row">
        <Button
          disabled={
            workflow.busy || draft.status !== "ready" || !!draft.missing.length
          }
          onClick={() => workflow.send("haan", "decision")}
        >
          <Check size={18} />
          {draft.fields.visibility === "shared"
            ? hi
              ? "हाँ, सहेजें और साझा करें"
              : "Yes, save & share"
            : hi
              ? "हाँ, निजी तौर पर सहेजें"
              : "Yes, save privately"}
        </Button>
        <Button
          variant="outline"
          disabled={workflow.busy}
          onClick={() => {
            setEditing(true);
            if (draft.status === "ready") workflow.send("nahi", "decision");
          }}
        >
          {hi ? "नहीं, सुधार करें" : "No, make a correction"}
        </Button>
        {draft.guidance.details && (
          <Button
            variant="outline"
            disabled={speech.muted || workflow.busy}
            onClick={() => speech.readDetails(draft.guidance)}
          >
            <Volume2 size={17} />
            {hi ? "विवरण सुनें" : "Read details aloud"}
          </Button>
        )}
        <Button
          variant="ghost"
          disabled={workflow.busy}
          onClick={() => workflow.send("cancel", "decision")}
        >
          {hi ? "मसौदा रद्द करें" : "Cancel draft"}
        </Button>
      </div>
      {(editing || draft.status === "paused" || !!draft.missing.length) && (
        <div className="draft-editor">
          <h3>Correct the draft</h3>
          <FieldsForm
            workflow={workflow}
            key={`${draft.id}-${draft.version}`}
            initial={draft.fields}
            busy={workflow.busy}
            label="Update & review again"
            onSubmit={(fields) =>
              workflow.mutate(
                `/drafts/${draft.id}`,
                { fields, expected_version: draft.version },
                "PATCH",
              )
            }
          />
        </div>
      )}
    </section>
  );
}

export function BatchActions({
  batch,
  user,
  workflow,
  onUpdated,
}: {
  batch: Batch;
  user: User;
  workflow: Workflow;
  onUpdated: (b: Batch) => void;
}) {
  const [reviewed, setReviewed] = useState(false);
  useEffect(() => setReviewed(false), [batch.id, batch.version]);
  if (user.role === "worker" && batch.visibility === "private")
    return (
      <div className="share-review">
        <h3>Share this exact record?</h3>
        <p className="muted">
          This sends {batch.quantity} pieces at {money(batch.rate_paise)} per
          piece, due {batch.due_date}, including the material notes shown above,
          to {batch.contractor}. Your contractor can acknowledge or decline.
          Sharing cannot be undone in this release.
        </p>
        <Button
          disabled={workflow.busy}
          onClick={async () => {
            const r = await workflow.mutate(`/batches/${batch.id}/share`, {
              expected_version: batch.version,
            });
            if (r) onUpdated(r as unknown as Batch);
          }}
        >
          <Share2 size={17} />
          Share version {batch.version} for review
        </Button>
      </div>
    );
  if (user.role === "contractor" && batch.acknowledgement === "pending")
    return (
      <div className="share-review">
        <h3>Review shared terms · version {batch.version}</h3>
        <p>
          Scope: issue terms only. Acknowledgement does not confirm completed
          work, wages or payment.
        </p>
        <label className="checkbox-label">
          <input
            type="checkbox"
            checked={reviewed}
            onChange={(e) => setReviewed(e.target.checked)}
          />
          I reviewed the quantities, rate, deadline and material notes above.
        </label>
        <div className="action-row">
          {(["acknowledged", "declined"] as const).map((decision) => (
            <Button
              key={decision}
              variant={decision === "declined" ? "outline" : "default"}
              disabled={!reviewed || workflow.busy}
              onClick={async () => {
                const r = await workflow.mutate(
                  `/batches/${batch.id}/acknowledge`,
                  {
                    expected_version: batch.version,
                    snapshot_hash: batch.snapshot_hash,
                    decision,
                  },
                );
                if (r) onUpdated(r as unknown as Batch);
              }}
            >
              {decision === "acknowledged"
                ? "Acknowledge these terms"
                : "Decline these terms"}
            </Button>
          ))}
        </div>
      </div>
    );
  return null;
}

export function Composer({
  workflow,
  aiStatus,
  role,
  diagnosticsEnabled,
}: {
  workflow: Workflow;
  aiStatus: string;
  role: User["role"];
  diagnosticsEnabled: boolean;
}) {
  const container = useRef<HTMLElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const startButton = useRef<HTMLButtonElement>(null);
  const languageChoice = useRef<HTMLButtonElement>(null);
  const autoSendTimer = useRef<number | null>(null);
  const [voiceMode, setVoiceMode] = useState(false);
  const [choosingLanguage, setChoosingLanguage] = useState(false);
  const [autoSend, setAutoSend] = useState(true);
  const [pendingSend, setPendingSend] = useState(false);
  const { speech } = workflow;
  const hi = speech.language === "hi";
  const waiting = workflow.busy || workflow.clientBusy || !workflow.thread;
  const locked = voiceMode && (waiting || speech.speaking);
  const status: Record<string, LocalizedText> = {
    active: { en: "Gemini active", hi: "Gemini सक्रिय" },
    configured: { en: "Gemini configured · awaiting first turn", hi: "Gemini कॉन्फ़िगर है · पहला संदेश बाकी" },
    disabled: { en: "Gemini off · local commands", hi: "Gemini बंद है · स्थानीय कमांड" },
    missing_key: { en: "Local commands · Gemini key missing", hi: "स्थानीय कमांड · Gemini कुंजी नहीं है" },
    quota: { en: "Local commands · Gemini quota reached", hi: "स्थानीय कमांड · Gemini सीमा पूरी" },
    timeout: { en: "Local commands · Gemini timed out", hi: "स्थानीय कमांड · Gemini ने समय पर जवाब नहीं दिया" },
    invalid_response: { en: "Local commands · invalid Gemini response", hi: "स्थानीय कमांड · Gemini का जवाब अमान्य है" },
    authentication: { en: "Local commands · Gemini authentication failed", hi: "स्थानीय कमांड · Gemini प्रमाणीकरण विफल" },
    model_unavailable: { en: "Local commands · Gemini model unavailable", hi: "स्थानीय कमांड · Gemini मॉडल उपलब्ध नहीं है" },
  };
  const aiLabel = status[aiStatus]?.[speech.language] ??
    (hi ? "स्थानीय कमांड · Gemini उपलब्ध नहीं है" : "Local commands · Gemini unavailable");

  useLayoutEffect(() => {
    if (!voiceMode || locked) return;
    const restoreFocus = () => field.current?.focus({ preventScroll: true });
    restoreFocus();
    const frame = window.requestAnimationFrame(restoreFocus);
    const refocusOnReturn = () => {
      if (document.visibilityState === "visible" &&
          !document.activeElement?.matches("input, textarea, select, [contenteditable=true]")) {
        restoreFocus();
      }
    };
    window.addEventListener("focus", refocusOnReturn);
    document.addEventListener("visibilitychange", refocusOnReturn);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("focus", refocusOnReturn);
      document.removeEventListener("visibilitychange", refocusOnReturn);
    };
  }, [voiceMode, locked]);

  useEffect(() => {
    if (choosingLanguage) languageChoice.current?.focus({ preventScroll: true });
  }, [choosingLanguage]);

  useEffect(() => () => {
    if (autoSendTimer.current !== null) window.clearTimeout(autoSendTimer.current);
  }, []);

  function cancelAutoSend() {
    if (autoSendTimer.current === null) return;
    window.clearTimeout(autoSendTimer.current);
    autoSendTimer.current = null;
    setPendingSend(false);
  }

  function toggleVoiceMode() {
    if (voiceMode) {
      cancelAutoSend();
      setVoiceMode(false);
      setAutoSend(true);
      speech.setTurnCue(false);
      speech.setVoiceMuted(true);
    } else {
      setChoosingLanguage(!choosingLanguage);
    }
  }

  function startVoice(language: Language) {
    speech.changeLanguage(language);
    setChoosingLanguage(false);
    setVoiceMode(true);
    field.current?.focus({ preventScroll: true });
    speech.setTurnCue(true);
    speech.setVoiceMuted(false, { text: autoSend ? {
      en: "We’ll speak English. Use Wispr Flow after I finish. Your completed dictation will send automatically.",
      hi: "हम हिंदी में बात करेंगे। मेरे बोलने के बाद Wispr Flow से बोलें। पूरी कमांड अपने आप भेजी जाएगी।",
    } : {
      en: "We’ll speak English. Use Wispr Flow after I finish. Press Send to submit the command.",
      hi: "हम हिंदी में बात करेंगे। मेरे बोलने के बाद Wispr Flow से बोलें। कमांड के लिए भेजें दबाएं।",
    } });
  }

  function submitTurn(turn: string) {
    workflow.setCommand(turn);
    if (isReviewDecision(turn)) return;
    if (!autoSend) {
      void workflow.send(turn);
      return;
    }
    setPendingSend(true);
    autoSendTimer.current = window.setTimeout(() => {
      autoSendTimer.current = null;
      setPendingSend(false);
      const target = field.current;
      if (target && document.activeElement === target && target.value === turn && workflow.acceptsVoiceTurn())
        void workflow.send(turn, "auto");
    }, autoSendDelay);
  }
  useEffect(() => {
    const composer = container.current;
    const workspace = composer?.parentElement;
    if (!composer || !workspace) return;
    const observer = new ResizeObserver(() =>
      workspace.style.setProperty(
        "--composer-height",
        `${composer.offsetHeight}px`,
      ),
    );
    observer.observe(composer);
    return () => {
      observer.disconnect();
      workspace.style.removeProperty("--composer-height");
    };
  }, []);
  return (
    <section
      ref={container}
      className="composer"
      aria-label={hi ? "बोलकर या लिखकर कमांड दें" : "Voice and text commands"}
    >
      <div className="composer-heading">
        <AudioLines size={20} />
        <strong lang={speech.language}>
          {hi ? "आवाज़ और लिखित कमांड" : "Voice and text commands"}
        </strong>
        <Button ref={startButton} type="button" variant={voiceMode ? "outline" : "default"}
          onClick={toggleVoiceMode} aria-expanded={choosingLanguage} aria-controls={choosingLanguage ? "voice-language-start" : undefined}
          className="voice-mode-toggle" lang={speech.language}>
          <AudioLines size={23} aria-hidden="true" />
          {voiceMode
            ? (hi ? "बातचीत खत्म करें" : "End voice conversation")
            : (hi ? "आवाज़ में बातचीत शुरू करें" : "Start voice conversation")}
        </Button>
        <span aria-live="polite">{aiLabel}</span>
      </div>
      {choosingLanguage && (
        <fieldset id="voice-language-start" className="voice-language-start"
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              setChoosingLanguage(false);
              startButton.current?.focus();
            }
          }}>
          <legend>English or Hindi? <span lang="hi">अंग्रेज़ी या हिंदी?</span></legend>
          <label lang={speech.language}>
            <input type="checkbox" checked={autoSend} onChange={(event) => setAutoSend(event.target.checked)}
              aria-describedby="voice-auto-send-note" />
            {hi ? " पूरी कमांड अपने आप भेजें" : " Automatically send finished dictation"}
          </label>
          <p id="voice-auto-send-note" lang={speech.language}>
            {hi
              ? "अपने आप भेजना चालू हो तो Wispr Flow की पूरी पंक्ति भेजी जाएगी। सहेजने के लिए अलग से पुष्टि करें।"
              : "With auto-send on, completed Wispr Flow pastes are sent for the whole conversation."}
          </p>
          <label lang={speech.language}>
            <input type="checkbox" checked={speech.autoDetails}
              onChange={(event) => speech.changeAutoDetails(event.target.checked)} />
            {hi ? " इस सत्र में निजी विवरण भी अपने आप बोलें" : " Automatically read private details aloud in this session"}
          </label>
          <div className="voice-language-choices">
            <Button ref={hi ? undefined : languageChoice} type="button" lang="en" onClick={() => startVoice("en")}>
              English
            </Button>
            <Button ref={hi ? languageChoice : undefined} type="button" lang="hi" onClick={() => startVoice("hi")}>
              हिन्दी
            </Button>
          </div>
        </fieldset>
      )}
      {voiceMode && (
        <p className="voice-turn" role="status" lang={speech.language}>
          {waiting
            ? (hi ? "कमांड पर काम हो रहा है…" : "Working on your turn…")
            : speech.speaking
              ? (hi ? "मार्गदर्शन सुनें, फिर बोलें।" : "Agent speaking. Wait before dictating.")
              : isReviewDecision(workflow.command)
                ? (hi ? "यह फैसला भेजने के लिए भेजें दबाइए।" : "Press Send to submit this decision.")
                : (hi ? "अब आपकी बारी है। Wispr Flow शॉर्टकट से बोलें।" : "Your turn. Use your Wispr Flow shortcut.")}
        </p>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          cancelAutoSend();
          if (!waiting && !locked)
            void workflow.send(voiceMode ? stripSpokenSend(workflow.command) : workflow.command);
        }}
      >
        <label className="sr-only" htmlFor="command" lang={speech.language}>
          {hi
            ? "कमांड। Wispr Flow से बोलें या टाइप करें।"
            : "Command · dictate with Wispr Flow or type"}
        </label>
        <div className="composer-input">
          <textarea
            id="command"
            ref={field}
            rows={2}
            maxLength={2000}
            aria-describedby="voice-command-help"
            placeholder={
              hi
                ? role === "worker"
                  ? "जैसे: असलम ने 25 ब्लाउज़ दिए, दर 80 रुपये, शुक्रवार तक…"
                  : "जैसे: मेरा हिसाब खोलो…"
                : role === "worker"
                  ? "Try: Aslam gave 25 blouse, rate 80 rupees, Friday…"
                  : "Try: show A104, or mera hisaab dikhao…"
            }
            value={workflow.command}
            onBlur={cancelAutoSend}
            onKeyDown={(event) => {
              if (event.key === "Escape" && autoSendTimer.current !== null) {
                event.preventDefault();
                cancelAutoSend();
              }
            }}
            onPaste={(event) => {
              if (!voiceMode) return;
              if (autoSendTimer.current !== null || !workflow.acceptsVoiceTurn()) {
                event.preventDefault();
                return;
              }
              const turn = wisprFlowDesktop.fromInsertion(
                event.clipboardData.getData("text/plain"), event.currentTarget.value, event.nativeEvent.isTrusted,
                autoSend,
              );
              if (!turn || turn.length > 2000) return;
              event.preventDefault();
              submitTurn(turn);
            }}
            onChange={(e) => {
              if (autoSendTimer.current !== null) {
                cancelAutoSend();
              } else if (voiceMode) {
                if (!workflow.acceptsVoiceTurn()) return;
                const turn = wisprFlowDesktop.fromPasteEdit(
                  e.target.value, workflow.command, e.nativeEvent as InputEvent,
                  autoSend,
                );
                if (turn && turn.length <= 2000) {
                  submitTurn(turn);
                  return;
                }
              }
              workflow.setCommand(e.target.value);
            }}
          />
          <Button
            type="submit"
            disabled={
              waiting || locked || !workflow.command.trim()
            }
          >
            <Send size={18} />
            {workflow.busy
              ? hi
                ? "भेज रहे हैं…"
                : "Sending…"
              : hi
                ? "भेजें"
                : "Send"}
          </Button>
        </div>
      </form>
      {pendingSend && (
        <div className="voice-pending">
          <span role="status">{hi ? "कमांड भेजने वाली है…" : "Sending dictation shortly…"}</span>
          <Button type="button" variant="outline" onClick={cancelAutoSend}
            onPointerDown={(event) => event.preventDefault()}>
            {hi ? "अपने आप भेजना रोकें" : "Cancel auto-send"}
          </Button>
        </div>
      )}
      <p id="voice-command-help" lang={speech.language}>
        {voiceMode
          ? autoSend
            ? (hi ? "Wispr Flow में बोलना खत्म करें। सहेजने के लिए पुष्टि का बटन दबाएं।" : "Finish dictation in Wispr Flow. Use the confirmation button to save.")
            : (hi ? "Wispr Flow से बोलें और भेजें दबाएं। पुष्टि अलग से दें।" : "Dictate with Wispr Flow, then press Send. Confirm in a separate turn.")
          : (hi ? "Wispr Flow से बोलें या टाइप करें। पूरा लिखा हुआ जाँचें, फिर भेजें दबाएं।"
                : "Dictate with Wispr Flow or type. Review the complete text, then press Send.")}
      </p>
      <SpeechControls speech={speech} />
      {diagnosticsEnabled && (
        <details className="voice-diagnostics">
          <summary>Developer voice diagnostics</summary>
          <ol aria-label="Recent speech events">
            {speech.diagnostics.slice().reverse().map((entry, index) => (
              <li key={`${entry.id}-${index}`}>
                #{entry.id} · {entry.language} · {entry.detail ? "details" : "guidance"} · {entry.state}
                {entry.reason && ` · ${entry.reason}`}
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}
