"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, money, type Batch, type User } from "@/lib/api";
import { useCamera } from "@/lib/camera";
import type { Workflow } from "@/lib/workflow";
import { Button } from "./ui/button";

export const conditions = {
  stain: "Stain", tear: "Tear", defect: "Defect", other: "Other",
} as const;
type Condition = keyof typeof conditions;

type Photo = {
  id: string;
  label: string | null;
  piece: number | null;
  condition: Condition;
  notes: string;
  recorded_at: string;
  captured_at: string | null;
  visibility: "private" | "shared" | "acknowledged";
  version: number;
};
type Flag = { label: string; piece: number; condition: Condition; outcome: string; evidence_ids: string[] };
type EvidenceResult = {
  evidence: Photo[];
  discrepancies: Flag[];
  return_status: "pending" | "confirmed" | null;
  current_rate_paise: number;
  rates: { batch_id: string; rate_paise: number }[];
  patterns: { reason: string; prior_batches: string[] }[];
  review_drafts: { id: string; created_at: string; flags: Flag[]; observations: Photo[] }[];
};

function photoData(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
    reader.readAsDataURL(file);
  });
}

export function EvidencePanel({ batch, user, workflow, panel, revision, focusPhoto }: {
  batch: Batch; user: User; workflow: Workflow; panel: string; revision: number; focusPhoto: string;
}) {
  const [data, setData] = useState<EvidenceResult | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [saving, setSaving] = useState(false);
  const [opened, setOpened] = useState("");
  const [failed, setFailed] = useState(false);
  const handled = useRef(0);
  const camera = useCamera();
  const worker = user.role === "worker";
  const base = `/batches/${batch.id}/evidence`;
  const disabled = workflow.busy || saving || !workflow.thread;

  function say(en: string, hi: string, error = false) {
    workflow.speech.allowNext();
    workflow.speech.announce({ text: { en, hi } }, error);
  }

  async function startCamera() {
    setSaving(true);
    workflow.updateClientBusy(true);
    try {
      if (await camera.open())
        say("Camera is ready. Say take photo when the preview is visible.",
            "कैमरा तैयार है। तस्वीर दिखे तो फ़ोटो खींचो कहें।");
    } catch {
      say("The camera is unavailable. Check browser permission or upload a photo.",
          "कैमरा उपलब्ध नहीं है। ब्राउज़र की अनुमति जाँचें या फ़ोटो अपलोड करें।", true);
    } finally {
      setSaving(false);
      workflow.updateClientBusy(false);
    }
  }

  async function takePhoto() {
    setSaving(true);
    workflow.updateClientBusy(true);
    try {
      const photo = await camera.capture();
      if (!photo) {
        say("Open the camera and wait for the preview before taking a photo.",
            "फ़ोटो खींचने से पहले कैमरा खोलें और तस्वीर दिखने तक रुकें।", true);
        return;
      }
      setFile(photo);
      say("Photo captured. To save it privately, say save photo and give the piece number and condition.",
          "फ़ोटो ली गई। निजी रूप से सहेजने के लिए फ़ोटो सहेजो कहें और पीस नंबर व हालत बताएं।");
    } catch {
      say("The photo could not be captured. Try again or upload a photo.",
          "फ़ोटो नहीं ली जा सकी। फिर कोशिश करें या फ़ोटो अपलोड करें।", true);
    } finally {
      setSaving(false);
      workflow.updateClientBusy(false);
    }
  }

  useEffect(() => {
    let active = true;
    api<EvidenceResult>(base)
      .then((result) => { if (active) { setData(result); setFailed(false); } })
      .catch((error) => { if (active) { setData(null); setFailed(true); workflow.reportError(error); } });
    return () => { active = false; };
  }, [base, revision, batch.version]);

  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  useEffect(() => {
    if (focusPhoto) setOpened(focusPhoto);
  }, [focusPhoto, revision]);

  useEffect(() => {
    if (panel !== "capture") {
      camera.close();
      setFile(null);
    }
  }, [panel]);

  useEffect(() => {
    const request = workflow.clientAction;
    if (!worker || panel !== "capture" || workflow.busy || !request || handled.current === request.id) return;
    const action = request.action;
    handled.current = request.id;
    switch (action.type) {
      case "camera_open":
        if (action.batch_id === batch.id) void startCamera();
        break;
      case "camera_capture":
        void takePhoto();
        break;
      case "camera_close":
        camera.close();
        setFile(null);
        say("Camera closed. You can open it again or upload a photo.",
            "कैमरा बंद हुआ। इसे फिर खोलें या फ़ोटो अपलोड करें।");
        break;
      case "photo_save":
        if (file) void saveFile(file, action.piece, action.condition, action.notes, null);
        else say("Take a photo or select a file before saving.", "सहेजने से पहले फ़ोटो खींचें या फ़ाइल चुनें।", true);
        break;
    }
  }, [workflow.clientAction, workflow.busy, panel, worker, batch.id]);

  async function saveFile(photo: File, piece: number | null, condition: string, notes: string, capturedAt: string | null) {
    if (photo.size > 5 * 1024 * 1024) {
      say("Choose a photo of up to 5 MB.", "5 एमबी तक की फ़ोटो चुनें।", true);
      return;
    }
    setSaving(true);
    workflow.updateClientBusy(true);
    try {
      const result = await workflow.mutate(base, {
        expected_version: batch.version,
        image_base64: await photoData(photo),
        piece,
        condition,
        notes,
        captured_at: capturedAt,
      });
      if (result) {
        setFile(null);
        camera.close();
      }
    } catch (error) {
      workflow.reportError(error);
    } finally {
      setSaving(false);
      workflow.updateClientBusy(false);
    }
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || disabled) return;
    const fields = new FormData(event.currentTarget);
    const captureTime = String(fields.get("captureTime") || "");
    await saveFile(file, fields.get("piece") ? Number(fields.get("piece")) : null,
      String(fields.get("condition")), String(fields.get("notes")), captureTime ? new Date(captureTime).toISOString() : null);
  }

  function prepare(photo: Photo, action: "label" | "share" | "acknowledge", piece?: number | null) {
    return workflow.mutate(`${base}/${photo.id}/prepare`, {
      action, piece, expected_version: photo.version, thread_id: workflow.thread,
    });
  }

  return (
    <section className="settlement-subpanel" aria-label="Batch evidence">
      <h3>Batch evidence</h3>
      <p className="muted">A label links a photo to a piece. Review the recorded condition and time alongside the return.</p>
      {failed && <p role="alert">Evidence could not be loaded. Refresh and try again.</p>}
      {worker && panel === "capture" && (
        <form className="settlement-form" onSubmit={upload}>
          <h4>Record condition at handover</h4>
          <div className="action-row">
            {camera.stream ? (
              <>
                <Button type="button" variant="outline" disabled={disabled} onClick={() => void takePhoto()}>Take photo</Button>
                <Button type="button" variant="outline" onClick={camera.close}>Close camera</Button>
              </>
            ) : (
              <Button type="button" variant="outline" disabled={disabled} onClick={() => void startCamera()}>Start camera</Button>
            )}
          </div>
          {camera.stream && <video ref={camera.video} className="evidence-image" autoPlay playsInline muted aria-label="Live camera preview" />}
          <div className="detail-grid">
            <label>Camera
              <input type="file" capture="environment" accept="image/jpeg,image/png,image/webp"
                onChange={(event) => setFile(event.target.files?.[0] || null)} />
            </label>
            <label>Upload a photo
              <input type="file" accept="image/jpeg,image/png,image/webp"
                onChange={(event) => setFile(event.target.files?.[0] || null)} />
            </label>
            <label>Piece number (optional)
              <input name="piece" type="number" min="1" max={batch.quantity} step="1" />
            </label>
            <label>Observed condition
              <select name="condition" required defaultValue="">
                <option value="" disabled>Choose a condition</option>
                {Object.entries(conditions).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
              </select>
            </label>
            <label>When taken (optional)
              <input name="captureTime" type="datetime-local" />
            </label>
          </div>
          <label>Material-condition notes <textarea name="notes" maxLength={1000} rows={2} /></label>
          {preview && <img className="evidence-image" src={preview} alt="Selected photo preview" />}
          <Button type="submit" disabled={disabled || !file}>Save photo privately</Button>
        </form>
      )}
      {panel === "discrepancies" && data && (
        <div className="settlement-subpanel">
          <h4>Possible discrepancies</h4>
          {!data.discrepancies.length && <p>No earlier labelled photo matched the visible return findings.</p>}
          {data.discrepancies.map((flag) => (
            <article key={flag.label} className="info-note">
              <strong>{flag.label}</strong>
              <p>An earlier record shows {conditions[flag.condition].toLowerCase()} on this piece. The {data.return_status} return lists it as {flag.outcome} for the same condition.</p>
              <div className="action-row">
                {flag.evidence_ids.map((id, index) => (
                  <Button key={id} variant="outline" disabled={disabled}
                    onClick={() => void workflow.runBatchAction({ tool: "evidence_lookup", batch_ref: batch.id, photo_id: id })}>
                    Open earlier photo {index + 1}
                  </Button>
                ))}
                {worker && !workflow.review && (
                  <Button disabled={disabled} onClick={() => void workflow.runBatchAction({ tool: "private_review", batch_ref: batch.id, piece: flag.piece })}>
                    Review private draft
                  </Button>
                )}
              </div>
            </article>
          ))}
          <h4>Comparable rates</h4>
          <p>Current rate {money(data.current_rate_paise)} per piece. Prior shared, acknowledged batches for the same worker, contractor and item are shown below.</p>
          {!data.rates.length && <p>No comparable earlier batches.</p>}
          <ul>{data.rates.map((rate) => <li key={rate.batch_id}>{rate.batch_id} · {money(rate.rate_paise)} per piece</li>)}</ul>
          <h4>Repeated rejection reasons</h4>
          {!data.patterns.length && <p>No reason matches at least three prior comparable confirmed returns.</p>}
          {data.patterns.map((pattern) => (
            <p key={pattern.reason}>“{pattern.reason}” also appears in {pattern.prior_batches.join(", ")}.</p>
          ))}
          {worker && !!data.review_drafts.length && (
            <div>
              <h4>Private review drafts</h4>
              {data.review_drafts.map((draft) => (
                <details key={draft.id}>
                  <summary>{draft.flags.map((flag) => flag.label).join(", ")} · {new Date(draft.created_at).toLocaleString()}</summary>
                  {draft.observations.map((item) => <p key={item.id}>{item.label} · {conditions[item.condition]} · {item.notes}</p>)}
                </details>
              ))}
            </div>
          )}
        </div>
      )}
      <h4>Recorded photos</h4>
      {data && !data.evidence.length && <p>No visible photos for this batch.</p>}
      {data?.evidence.map((photo) => (
        <article className="info-note evidence-record" key={photo.id}>
          <button className="text-button" aria-expanded={opened === photo.id}
            onClick={() => {
              if (opened === photo.id) setOpened("");
              else void workflow.runBatchAction({ tool: "evidence_lookup", batch_ref: batch.id, photo_id: photo.id });
            }}>
            {photo.label || "Unlabelled photo"} · {conditions[photo.condition]}
          </button>
          {" "}<span className="badge">{photo.visibility}</span>
          {opened === photo.id && (
            <>
              <img className="evidence-image" src={`/api${base}/${photo.id}/photo`} alt={`${conditions[photo.condition]} recorded on ${photo.label || "an unlabelled piece"}`} />
              <p>Recorded {new Date(photo.recorded_at).toLocaleString()}{photo.captured_at ? ` · Reported capture ${new Date(photo.captured_at).toLocaleString()}` : ""}</p>
              {photo.notes && <p>{photo.notes}</p>}
              {!workflow.review && (
                <div className="action-row">
                  {worker && (
                    <form className="evidence-label" onSubmit={(event) => {
                      event.preventDefault();
                      const label = new FormData(event.currentTarget).get("label");
                      void prepare(photo, "label", label ? Number(label) : null);
                    }}>
                      <label>Piece label <input name="label" type="number" min="1" max={batch.quantity}
                        step="1" defaultValue={photo.piece ?? ""} key={photo.version} /></label>
                      <Button type="submit" variant="outline" disabled={disabled}>Review label change</Button>
                    </form>
                  )}
                  {worker && photo.visibility === "private" && batch.acknowledgement === "acknowledged" && (
                    <Button disabled={disabled} onClick={() => void prepare(photo, "share")}>Review sharing</Button>
                  )}
                  {!worker && photo.visibility === "shared" && (
                    <Button disabled={disabled} onClick={() => void prepare(photo, "acknowledge")}>Review acknowledgement</Button>
                  )}
                </div>
              )}
            </>
          )}
        </article>
      ))}
    </section>
  );
}
