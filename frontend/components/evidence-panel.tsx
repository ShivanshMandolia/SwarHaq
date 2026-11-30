"use client";

import { useEffect, useState } from "react";
import { api, money, type Batch, type User } from "@/lib/api";
import type { Condition } from "@/lib/client-actions";
import type { Workflow } from "@/lib/workflow";
import { Button } from "./ui/button";
import { EvidenceCapture, conditions } from "./evidence-capture";

export { conditions } from "./evidence-capture";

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
type Flag = { label: string; piece: number; condition: Condition; outcome: string; evidence_ids: string[]; return_id: string };
type EvidenceResult = {
  evidence: Photo[];
  photo_details: Record<string, { uploader: string; shared_at: string | null; acknowledged_at: string | null }>;
  return_sources: Record<string, { at: string; reason: string; piece_paise: number }>;
  discrepancies: Flag[];
  return_status: "pending" | "confirmed" | null;
  current_rate_paise: number;
  rates: { batch_id: string; rate_paise: number }[];
  patterns: { reason: string; prior_batches: string[] }[];
  review_drafts: { id: string; created_at: string; flags: Flag[]; observations: Photo[] }[];
};

export function EvidencePanel({ batch, user, workflow, panel, revision, focusPhoto }: {
  batch: Batch; user: User; workflow: Workflow; panel: string; revision: number; focusPhoto: string;
}) {
  const [data, setData] = useState<EvidenceResult | null>(null);
  const [opened, setOpened] = useState("");
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const worker = user.role === "worker";
  const hi = workflow.speech.language === "hi";
  const tr = (en: string, hindi: string) => hi ? hindi : en;
  const dateTime = (value: string) => new Date(value).toLocaleString(tr("en-IN", "hi-IN"));
  const base = `/batches/${batch.id}/evidence`;
  const disabled = workflow.busy || workflow.clientBusy || !workflow.thread;

  useEffect(() => {
    let active = true;
    api<EvidenceResult>(base)
      .then((result) => { if (active) { setData(result); setFailed(false); } })
      .catch((error) => { if (active) { setData(null); setFailed(true); workflow.reportError(error); } });
    return () => { active = false; };
  }, [base, revision, batch.version]);

  useEffect(() => {
    if (focusPhoto) setOpened(focusPhoto);
  }, [focusPhoto, revision]);

  function prepare(photo: Photo, action: "label" | "share" | "acknowledge", piece?: number | null) {
    return workflow.mutate(`${base}/${photo.id}/prepare`, {
      action, piece, expected_version: photo.version, thread_id: workflow.thread,
    });
  }

  const canGroup = worker && batch.acknowledgement === "acknowledged" && !workflow.review
    && (data?.evidence.filter((photo) => photo.visibility === "private").length ?? 0) >= 2;
  const chosen = data?.evidence.filter((photo) => photo.visibility === "private" && selected.includes(photo.id)) ?? [];

  async function prepareGroup() {
    const result = await workflow.mutate(`${base}/prepare-share`, {
      thread_id: workflow.thread, photos: chosen.map(({ id, version }) => ({ id, version })),
    });
    if (result?.review) setSelected([]);
  }

  function photoMetadata(photo: Photo) {
    const meta = data?.photo_details[photo.id];
    return <div className="record-meta">
      {meta && <p>{tr("Uploaded by", "फ़ोटो जोड़ी")} {meta.uploader}</p>}
      <p>{tr("Received by SwarHaq", "स्वर हक़ में दर्ज")} · {dateTime(photo.recorded_at)}</p>
      {photo.captured_at && <p>{tr("Reported capture time", "बताया गया फ़ोटो का समय")} · {dateTime(photo.captured_at)}</p>}
      {meta?.shared_at && <p>{tr("Shared", "साझा किया")} · {dateTime(meta.shared_at)}</p>}
      {meta?.acknowledged_at && <p>{tr("Evidence acknowledged", "फ़ोटो देखने की पुष्टि")} · {dateTime(meta.acknowledged_at)}</p>}
      {photo.notes && <p>{photo.notes}</p>}
    </div>;
  }

  function returnSource(flag: Flag) {
    const source = data?.return_sources[flag.return_id];
    if (!source) return null;
    return <div className="record-meta">
      <p>{tr("Affected pieces", "संबंधित पीस")} · 1 · {tr("Value at the agreed rate", "तय दर पर रकम")} · {money(source.piece_paise)}</p>
      <p>{tr("Return record", "वापसी का रिकॉर्ड")} · {dateTime(source.at)}</p>
      {source.reason && <p>{tr("Recorded reason", "दर्ज कारण")} · {source.reason}</p>}
    </div>;
  }

  return (
    <section className="settlement-subpanel" aria-label="Batch evidence">
      <h3>{tr("Batch evidence", "बैच का साक्ष्य")} · {batch.id}</h3>
      <p className="muted">A label links a photo to a piece. Review the recorded condition and time alongside the return.</p>
      {failed && <p role="alert">Evidence could not be loaded. Refresh and try again.</p>}
      {worker && panel === "capture" && <EvidenceCapture batch={batch} workflow={workflow} />}
      {panel === "discrepancies" && data && (
        <div className="settlement-subpanel">
          <h4>{tr("Possible discrepancies", "संभावित अंतर")}</h4>
          {!data.discrepancies.length && <p>No earlier labelled photo matched the visible return findings.</p>}
          {data.discrepancies.map((flag) => (
            <article key={flag.label} className="info-note">
              <strong>{flag.label}</strong>
              <p>An earlier record shows {conditions[flag.condition].toLowerCase()} on this piece. The {data.return_status} return lists it as {flag.outcome} for the same condition.</p>
              {returnSource(flag)}
              {flag.evidence_ids.map((id) => {
                const photo = data.evidence.find((candidate) => candidate.id === id);
                return photo && <figure className="evidence-source" key={id}>
                  <img className="evidence-image" loading="lazy" src={`/api${base}/${id}/photo`}
                    alt={`${flag.label} · ${conditions[flag.condition]}`} />
                  <figcaption>{flag.label} · {conditions[flag.condition]}{photoMetadata(photo)}</figcaption>
                </figure>;
              })}
              <div className="action-row">
                {flag.evidence_ids.map((id, index) => (
                  <Button key={id} variant="outline" disabled={disabled}
                    onClick={() => void workflow.runBatchAction({ tool: "evidence_lookup", batch_ref: batch.id, photo_id: id })}>
                    Open earlier photo {index + 1}
                  </Button>
                ))}
                <Button variant="outline" disabled={disabled} onClick={() => void workflow.runBatchAction({ tool: "timeline", batch_ref: batch.id })}>
                  {tr("Open return timeline", "वापसी की घटनाएँ देखें")}
                </Button>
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
              <h4>{tr("Private review drafts", "निजी समीक्षा के मसौदे")}</h4>
              {data.review_drafts.map((draft) => (
                <details key={draft.id}>
                  <summary>{draft.flags.map((flag) => flag.label).join(", ")} · {new Date(draft.created_at).toLocaleString()}</summary>
                  {draft.observations.map((item) => <p key={item.id}>{item.label} · {conditions[item.condition]} · {dateTime(item.recorded_at)}{item.notes && ` · ${item.notes}`}</p>)}
                  {draft.flags.map((flag) => <div key={flag.label}><strong>{flag.label} · {flag.outcome}</strong>{returnSource(flag)}</div>)}
                </details>
              ))}
            </div>
          )}
        </div>
      )}
      <h4>Recorded photos</h4>
      {canGroup && <Button type="button" variant="outline" disabled={disabled || chosen.length < 2} onClick={() => void prepareGroup()}>
        {workflow.speech.language === "hi" ? `चुनी हुई फ़ोटो साझा करने की समीक्षा (${chosen.length})` : `Review selected photos (${chosen.length})`}
      </Button>}
      {data && !data.evidence.length && <p>No visible photos for this batch.</p>}
      {data?.evidence.map((photo) => (
        <article className="info-note evidence-record" key={photo.id}>
          {canGroup && photo.visibility === "private" && (
            <label><input type="checkbox" checked={selected.includes(photo.id)}
              disabled={disabled || chosen.length >= 20 && !selected.includes(photo.id)} onChange={(event) => {
                const checked = event.target.checked;
                setSelected((current) => checked ? [...current, photo.id] : current.filter((id) => id !== photo.id));
              }} /> {workflow.speech.language === "hi" ? "साझा करने के लिए चुनें" : "Select to share"} {photo.label}</label>
          )}
          <button className="text-button" aria-expanded={opened === photo.id}
            onClick={() => {
              if (opened === photo.id) setOpened("");
              else void workflow.runBatchAction({ tool: "evidence_lookup", batch_ref: batch.id, photo_id: photo.id });
            }}>
            {photo.label || "Unlabelled photo"} · {conditions[photo.condition]}
          </button>
          {" "}<span className={`badge ${photo.visibility === "acknowledged" ? "green" : photo.visibility === "private" ? "private" : ""}`}>
            {photo.visibility === "private" ? tr("Private", "निजी") : photo.visibility === "shared"
              ? tr("Shared · acknowledgement pending", "साझा · पुष्टि बाकी") : tr("Acknowledged", "पुष्टि हुई")}
          </span>
          {opened === photo.id && (
            <>
              <img className="evidence-image" src={`/api${base}/${photo.id}/photo`} alt={`${conditions[photo.condition]} recorded on ${photo.label || "an unlabelled piece"}`} />
              {photoMetadata(photo)}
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
                    <Button disabled={disabled} onClick={() => void prepare(photo, "acknowledge")}>{tr("Review evidence acknowledgement", "फ़ोटो देखने की पुष्टि जाँचें")}</Button>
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
