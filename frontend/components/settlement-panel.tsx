"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, money, type Batch, type User } from "@/lib/api";
import type { Guidance } from "@/lib/guidance";
import type { Workflow } from "@/lib/workflow";
import { Button } from "./ui/button";
import { conditions } from "./evidence-panel";

const outcomes = ["accepted", "rework", "rejected", "disputed"] as const;
const labels = { accepted: "Accepted", rework: "Rework", rejected: "Rejected", disputed: "Disputed" };
const findingsOutcomes = ["rejected", "disputed", "rework"] as const;
const eventNames: Record<string, string> = {
  issue_recorded: "Batch issued", issue_shared: "Terms shared",
  issue_acknowledged: "Terms acknowledged", issue_declined: "Terms declined",
  return_proposed: "Return proposed · awaiting worker decision at this step",
  return_confirmed: "Return confirmed · accepted work became payable",
  return_declined: "Return declined · wages unchanged",
  payment_proposed: "Payment proposed · awaiting receipt confirmation at this step",
  payment_confirmed: "Receipt confirmed · outstanding wages reduced",
  payment_declined: "Receipt declined · outstanding wages unchanged",
  demo_outcome: "Historical example · accepted work became payable",
  demo_payment_confirmed: "Historical example · receipt confirmed",
};
type Timeline = {
  pending: { kind: "return" | "payment"; payload: Record<string, number | string> } | null;
  events: {
    type: string; at: string; details?: { en: string; hi: string }; reason?: string;
    findings?: { label: string; outcome: string; condition: keyof typeof conditions }[];
  }[];
  guidance: Guidance;
};
type Receipt = { text: { en: string; hi: string }; guidance: Guidance };

export function SettlementPanel({ batch, user, workflow, panel, onPanel }: {
  batch: Batch; user: User; workflow: Workflow; panel: string; onPanel: (panel: string) => void;
}) {
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [shareConsent, setShareConsent] = useState(false);
  const handledReceipt = useRef(0);
  const [loadFailed, setLoadFailed] = useState(false);
  const [localError, setLocalError] = useState("");
  const path = `/batches/${batch.id}`;
  const language = workflow.speech.language;
  const contractor = user.role === "contractor";

  useEffect(() => {
    let current = true;
    setTimeline(null);
    setLoadFailed(false);
    api<Timeline>(`${path}/timeline`)
      .then((value) => { if (current) setTimeline(value); })
      .catch((error) => { if (current) { setLoadFailed(true); workflow.reportError(error); } });
    return () => { current = false; };
  }, [path, batch.version]);

  useEffect(() => {
    let current = true;
    setReceipt(null);
    setShareConsent(false);
    if (panel === "receipt") {
      api<Receipt>(`${path}/receipt`)
        .then((value) => { if (current) setReceipt(value); })
        .catch((error) => { if (current) workflow.reportError(error); });
    }
    return () => { current = false; };
  }, [path, batch.version, panel, language]);

  useEffect(() => {
    const request = workflow.clientAction;
    if (workflow.busy || request?.action.type !== "whatsapp_prepare" ||
        request.action.batch_id !== batch.id || request.id === handledReceipt.current || panel !== "receipt") return;
    handledReceipt.current = request.id;
    if (receipt) {
      setShareConsent(true);
      workflow.speech.announce({ text: {
        en: "The WhatsApp link is ready. Open WhatsApp, choose the recipient, and send the receipt yourself.",
        hi: "WhatsApp लिंक तैयार है। WhatsApp खोलें, पाने वाला व्यक्ति चुनें और रसीद खुद भेजें।",
      } });
    } else {
      workflow.speech.announce({ text: {
        en: "Review the receipt preview, then say prepare WhatsApp again.",
        hi: "रसीद जाँचें, फिर WhatsApp तैयार करने की कमांड दोबारा बोलें।",
      } });
    }
  }, [workflow.clientAction, workflow.busy, batch.id, panel]);

  function prepare(action: "return" | "payment" | "review", fields = {}) {
    return workflow.mutate(`${path}/settlement/prepare`, {
      action, fields, expected_version: batch.version, thread_id: workflow.thread,
    });
  }

  function submitReturn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const counts = Object.fromEntries(outcomes.map((key) => [key, Number(form.get(key))]));
    const findings = findingsOutcomes.flatMap((outcome) => {
      const numbers = String(form.get(`${outcome}_pieces`) || "").trim();
      return numbers ? numbers.split(/[,\s]+/).map((value) => ({
        piece: /^[0-9]+$/.test(value) ? Number(value) : null,
        outcome, condition: form.get(`${outcome}_condition`),
      })) : [];
    });
    void prepare("return", { ...counts, reason: form.get("reason"), findings });
  }

  function submitPayment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLocalError("");
    const form = new FormData(event.currentTarget);
    const match = /^(\d{1,13})(?:\.(\d{1,2}))?$/.exec(String(form.get("amount")).trim());
    if (!match) {
      const guidance = {
        text: { en: "Enter rupees with up to two decimal places.", hi: "रुपये में दशमलव के बाद ज़्यादा से ज़्यादा दो अंक भरें।" },
      };
      setLocalError(guidance.text[language]);
      workflow.speech.announce(guidance, true);
      return;
    }
    const amount = Number(match[1]) * 100 + Number((match[2] || "").padEnd(2, "0"));
    void prepare("payment", { amount_paise: amount, reference: form.get("reference") });
  }

  const disabled = workflow.busy || !workflow.thread;
  return (
    <div className="settlement">
      <h3>Returns and wages</h3>
      <div className="detail-grid">
        {[
          ["Confirmed payable", batch.payable_paise], ["Confirmed received", batch.received_paise],
          ["Confirmed outstanding", batch.balance_paise], ["Rework value", batch.rework_paise],
          ["Rejected value", batch.rejected_paise], ["Disputed value", batch.disputed_paise],
        ].map(([label, paise]) => (
          <div key={label}><span className="muted">{label}</span><strong>{money(Number(paise))}</strong></div>
        ))}
      </div>
      {batch.return_confirmed && (
        <p>{outcomes.map((key) => `${labels[key]}: ${batch.outcomes[key]}`).join(" · ")}</p>
      )}
      {timeline?.pending && (
        <div className="info-note">
          <h4>{timeline.pending.kind === "return" ? "Return" : "Payment"} awaiting worker confirmation</h4>
          <p>
            {timeline.pending.kind === "return"
              ? outcomes.map((key) => `${labels[key]}: ${timeline.pending?.payload[key]}`).join(" · ")
              : money(Number(timeline.pending.payload.amount_paise))}
          </p>
          {timeline.pending.payload.reason && <p>{timeline.pending.payload.reason}</p>}
          {!contractor && !workflow.review && (
            <Button disabled={disabled} onClick={() => void prepare("review")}>Review proposal</Button>
          )}
        </div>
      )}
      {contractor && !workflow.review && !batch.is_demo && !batch.settlement_pending && batch.acknowledgement === "acknowledged" && (
        !batch.return_confirmed ? (
          <form className="settlement-form" onSubmit={submitReturn}>
            <h4>Propose return</h4>
            <div className="detail-grid">
              {outcomes.map((key) => (
                <label key={key}>{labels[key]}
                  <input name={key} type="number" min="0" max={batch.quantity} step="1" required defaultValue={0} />
                </label>
              ))}
            </div>
            <label>Reason for exceptions<input name="reason" maxLength={500} /></label>
            <details>
              <summary>Link return findings to piece labels</summary>
              <p>Enter piece numbers separated by commas and choose their recorded condition.</p>
              {findingsOutcomes.map((outcome) => (
                <div className="detail-grid" key={outcome}>
                  <label>{labels[outcome]} piece numbers
                    <input name={`${outcome}_pieces`} placeholder="04, 09" />
                  </label>
                  <label>{labels[outcome]} condition
                    <select name={`${outcome}_condition`} defaultValue="">
                      <option value="">Choose a condition</option>
                      {Object.entries(conditions).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
                    </select>
                  </label>
                </div>
              ))}
            </details>
            <Button type="submit" disabled={disabled}>Review return</Button>
          </form>
        ) : batch.balance_paise > 0 && (
          <form className="settlement-form" onSubmit={submitPayment}>
            <h4>Record single-batch payment</h4>
            <label>Amount in rupees<input name="amount" inputMode="decimal" required /></label>
            <label>Payment reference<input name="reference" maxLength={80} required /></label>
            {localError && <p role="alert">{localError}</p>}
            <Button type="submit" disabled={disabled}>Review payment</Button>
          </form>
        )
      )}
      <div className="action-row">
        <Button variant="outline" disabled={disabled} onClick={() => {
          if (panel === "timeline") onPanel("settlement");
          else void workflow.runBatchAction({ tool: "timeline", batch_ref: batch.id });
        }}>Why this amount?</Button>
        {batch.received_paise > 0 && (
          <Button variant="outline" disabled={disabled} onClick={() => void workflow.runBatchAction({ tool: "receipt", batch_ref: batch.id })}>
            Preview WhatsApp receipt
          </Button>
        )}
      </div>
      {panel === "timeline" && (
        <section className="settlement-subpanel" aria-label="Financial timeline">
          <h4>Financial timeline</h4>
          <p>{batch.quantity} pieces × {money(batch.rate_paise)} = {money(batch.potential_paise)} potential</p>
          {loadFailed && <p>Timeline unavailable. Refresh the dashboard to try again.</p>}
          <ol>
            {timeline?.events.map((event, index) => (
              <li key={index}>
                <strong>{eventNames[event.type] || event.type}</strong>
                <small> {new Date(event.at).toLocaleString()}</small>
                {event.details && <p lang={language}>{event.details[language]}</p>}
                {event.reason && <p>{event.reason}</p>}
                {event.findings?.map((item) => <p key={item.label}>{item.label} · {item.outcome} · {conditions[item.condition]}</p>)}
              </li>
            ))}
          </ol>
          <p>Confirmed payable {money(batch.payable_paise)} − confirmed received {money(batch.received_paise)} = {money(batch.balance_paise)} outstanding.</p>
        </section>
      )}
      {panel === "receipt" && receipt && (
        <section className="settlement-subpanel" aria-label="WhatsApp receipt preview">
          <h4>Review your receipt</h4>
          <pre tabIndex={0}>{receipt.text[language]}</pre>
          <p>Copy the preview or open WhatsApp, choose the recipient, then review and send it yourself.</p>
          <label>
            <input type="checkbox" checked={shareConsent} onChange={(event) => setShareConsent(event.target.checked)} />
            {" "}I reviewed this receipt and want to open WhatsApp.
          </label>
          {shareConsent && (
            <p><a className="text-button" href={`https://wa.me/?text=${encodeURIComponent(receipt.text[language])}`}
              target="_blank" rel="noopener noreferrer">Open WhatsApp</a></p>
          )}
        </section>
      )}
    </div>
  );
}
