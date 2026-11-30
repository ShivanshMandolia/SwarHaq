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

export function EvidencePanel({ batch, user, workflow, panel, revision, focusPhoto }: {
  batch: Batch; user: User; workflow: Workflow; panel: string; revision: number; focusPhoto: string;
}) {
  const [data, setData] = useState<EvidenceResult | null>(null);
  const [opened, setOpened] = useState("");
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const worker = user.role === "worker";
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

  return (
    <section className="settlement-subpanel" aria-label="Batch evidence">
      <h3>Batch evidence</h3>
      <p className="muted">A label links a photo to a piece. Review the recorded condition and time alongside the return.</p>
      {failed && <p role="alert">Evidence could not be loaded. Refresh and try again.</p>}
      {worker && panel === "capture" && <EvidenceCapture batch={batch} workflow={workflow} />}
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
