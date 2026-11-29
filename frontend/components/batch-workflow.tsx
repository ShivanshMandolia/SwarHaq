"use client";
import { useEffect, useState } from "react";
import {
  AudioLines,
  Check,
  Send,
  Volume2,
  X,
  LockKeyhole,
  Share2,
  RefreshCw,
} from "lucide-react";
import { Button } from "./ui/button";
import { api, money, type Batch, type User } from "@/lib/api";
import type { Draft, Fields, Workflow } from "@/lib/workflow";

function FieldsForm({
  initial = {},
  onSubmit,
  busy,
  label,
}: {
  initial?: Fields;
  onSubmit: (fields: Fields) => void;
  busy: boolean;
  label: string;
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
      setError("Enter a rupee rate with at most two decimal places.");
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
    if (f.get("batch_id"))
      fields.batch_id = String(f.get("batch_id")).toUpperCase();
    setError("");
    onSubmit(fields);
  }
  return (
    <form onSubmit={submit}>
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
  const [editing, setEditing] = useState(false),
    [speechError, setSpeechError] = useState("");
  useEffect(() => {
    setEditing(false);
  }, [draft.version]);
  if (["committed", "cancelled"].includes(draft.status)) return null;
  function speak() {
    if (!("speechSynthesis" in window)) {
      setSpeechError(
        "Spoken playback is unavailable on this browser. The full readback is visible below.",
      );
      return;
    }
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(draft.readback);
    utterance.lang = "en-IN";
    utterance.onerror = () =>
      setSpeechError(
        "Playback unavailable. Please review the visible readback.",
      );
    speechSynthesis.speak(utterance);
  }
  return (
    <section className="panel draft-panel" aria-labelledby="draft-heading">
      <div className="section-heading">
        <div>
          <span className="eyebrow">
            BATCH {draft.fields.batch_id} · CHECK BEFORE YOU SAVE · VERSION{" "}
            {draft.version}
          </span>
          <h2 id="draft-heading">
            {draft.missing.length
              ? "A few details to finish"
              : "Does this look right?"}
          </h2>
        </div>
        <span className="badge private">
          {draft.fields.visibility === "shared" ? (
            <Share2 size={13} />
          ) : (
            <LockKeyhole size={13} />
          )}{" "}
          {draft.fields.visibility === "shared" ? "Will be shared" : "Only you"}
        </span>
      </div>
      <div className="draft-summary">
        <strong>{draft.fields.quantity ?? "—"} pieces</strong>
        <span>
          ×{" "}
          {draft.fields.rate_paise
            ? money(draft.fields.rate_paise)
            : "rate needed"}
        </span>
        <strong>{money(draft.potential_paise)}</strong>
        <small>potential value</small>
      </div>
      <p className="readback">{draft.readback}</p>
      {draft.missing.length > 0 && (
        <p className="info-note">
          Still needed:{" "}
          {draft.missing
            .map((m) => m.replace("_paise", "").replaceAll("_", " "))
            .join(", ")}
          . Answer in the command field or complete the form.
        </p>
      )}
      {draft.status === "paused" && (
        <p className="info-note">
          Nothing has been saved. Make a correction and review the updated
          draft.
        </p>
      )}
      <div className="action-row">
        <Button
          disabled={
            workflow.busy || draft.status !== "ready" || !!draft.missing.length
          }
          onClick={() => workflow.send("haan")}
        >
          <Check size={18} />
          {draft.fields.visibility === "shared"
            ? "Yes, save & share"
            : "Yes, save privately"}
        </Button>
        <Button
          variant="outline"
          disabled={workflow.busy}
          onClick={() => {
            setEditing(true);
            if (draft.status === "ready") workflow.send("nahi");
          }}
        >
          No, make a correction
        </Button>
        <Button variant="ghost" onClick={speak}>
          <Volume2 size={17} />
          Read aloud
        </Button>
        <Button
          variant="ghost"
          disabled={workflow.busy}
          onClick={() => workflow.send("cancel")}
        >
          Cancel draft
        </Button>
      </div>
      {speechError && (
        <p className="muted" role="status">
          {speechError}
        </p>
      )}
      {(editing || draft.status === "paused" || !!draft.missing.length) && (
        <div className="draft-editor">
          <h3>Correct the draft</h3>
          <FieldsForm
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
}: {
  workflow: Workflow;
  aiStatus: string;
  role: User["role"];
}) {
  return (
    <section className="composer" aria-label="Voice and text commands">
      <div className="composer-heading">
        <AudioLines size={20} />
        <strong>Your voice, a clear record</strong>
        <span>{aiStatus}</span>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          workflow.send();
        }}
      >
        <label className="sr-only" htmlFor="command">
          Command · dictate with Wispr Flow or type
        </label>
        <div className="composer-input">
          <textarea
            id="command"
            rows={2}
            maxLength={2000}
            placeholder={
              role === "worker"
                ? "Try: Aslam gave 25 blouse, rate 80 rupees, Friday…"
                : "Try: show A104, or mera hisaab dikhao…"
            }
            value={workflow.command}
            onFocus={() => {
              if (typeof speechSynthesis !== "undefined")
                speechSynthesis.cancel();
            }}
            onChange={(e) => workflow.setCommand(e.target.value)}
          />
          <Button
            type="submit"
            disabled={
              workflow.busy || !workflow.command.trim() || !workflow.thread
            }
          >
            <Send size={18} />
            {workflow.busy ? "Sending…" : "Send"}
          </Button>
        </div>
      </form>
      <p>
        Focus → dictate with Wispr Flow → wait for text → review → Send. Then
        send “haan” or “nahi” separately. Typing works too.
      </p>
    </section>
  );
}
