"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, money, type Batch, type User } from "@/lib/api";
import type { Guidance } from "@/lib/guidance";
import type { ReturnFields, Workflow } from "@/lib/workflow";
import { Button } from "./ui/button";
import { conditions } from "./evidence-panel";

const outcomes = ["accepted", "rework", "rejected", "disputed"] as const;
const labels = { accepted: "Accepted", rework: "Rework", rejected: "Rejected", disputed: "Disputed" };
const returnLabels = { accepted: "Approved (accepted)", rework: "Needs rework", rejected: "Rejected", disputed: "Disputed" };
const returnLabelsHi = { accepted: "स्वीकृत पीस", rework: "दोबारा काम वाले पीस", rejected: "अस्वीकृत पीस", disputed: "विवादित पीस" };
const findingsOutcomes = ["rejected", "disputed", "rework"] as const;
const eventNames: Record<string, string> = {
  issue_recorded: "Work recorded", issue_shared: "Terms shared", demo_issue: "Historical example · work recorded",
  issue_acknowledged: "Terms acknowledged", issue_declined: "Terms declined",
  evidence_recorded: "Photo recorded privately",
  evidence_label: "Photo label updated",
  evidence_share: "Photo shared",
  evidence_share_group: "Photos shared",
  evidence_acknowledge: "Photo acknowledgement recorded",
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
  pending: { kind: "return" | "payment"; at: string; payload: Record<string, number | string> } | null;
  events: {
    type: string; at: string; actor: string; photo_labels?: (string | null)[]; details?: { en: string; hi: string }; reason?: string; rework_instruction?: string;
    findings?: { label: string; outcome: string; condition: keyof typeof conditions }[];
  }[];
  guidance: Guidance;
};
type Receipt = { text: { en: string; hi: string }; guidance: Guidance };

function ReturnForm({ batch, initial, disabled, hi, submit }: {
  batch: Batch; initial: ReturnFields; disabled: boolean; hi: boolean; submit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const [counts, setCounts] = useState(() => ({
    accepted: String(initial.accepted ?? ""), rework: String(initial.rework ?? ""),
    rejected: String(initial.rejected ?? ""), disputed: String(initial.disputed ?? ""),
  }));
  const total = outcomes.reduce((sum, key) => sum + Number(counts[key]), 0);
  const complete = outcomes.every((key) => counts[key] !== "") && total === batch.quantity;
  const wording = hi ? returnLabelsHi : returnLabels;
  return (
    <form className="settlement-form" onSubmit={submit}>
      <h4>{hi ? "वापसी की समीक्षा" : "Return review"}</h4>
      <p>{hi ? `सभी ${batch.quantity} पीस की गिनती भरें। कोई पीस नहीं है तो 0 लिखें।` : `Account for all ${batch.quantity} pieces. Enter 0 for any empty category.`}</p>
      <div className="detail-grid">
        {outcomes.map((key) => (
          <label key={key}>{wording[key]}
            <input name={key} type="number" min="0" max={batch.quantity} step="1" required value={counts[key]}
              onChange={(event) => setCounts({ ...counts, [key]: event.target.value })} />
            <span>{money(Number(counts[key]) * batch.rate_paise)}</span>
          </label>
        ))}
      </div>
      <p role="status">{hi ? `${total} / ${batch.quantity} पीस दर्ज` : `${total} of ${batch.quantity} pieces entered`}</p>
      <p>{hi ? "कामगार की पुष्टि के बाद स्वीकृत काम की रकम देय होगी। दोबारा काम की रकम बाद की स्वीकृति पर निर्भर है।" : "Approved work becomes payable after worker confirmation. Rework value is conditional on later acceptance. Rejected and disputed amounts are outside confirmed wages."}</p>
      {Number(counts.rework) > 0 && (
        <label>{hi ? "कौन सा काम दोबारा करना है?" : "Rework instructions"}
          <textarea name="rework_instruction" maxLength={500} required defaultValue={initial.rework_instruction} />
        </label>
      )}
      <label>{hi ? "दोबारा काम, अस्वीकृति या विवाद का कारण" : "Reason for rework, rejection or dispute"}
        <textarea name="reason" maxLength={500} required={Number(counts.rework) + Number(counts.rejected) + Number(counts.disputed) > 0}
          defaultValue={initial.reason} />
      </label>
      <details>
        <summary>{hi ? "पीस के लेबल जोड़ें" : "Link return findings to piece labels"}</summary>
        <p>{hi ? "पीस नंबर अल्पविराम से अलग करें और हालत चुनें।" : "Enter piece numbers separated by commas and choose their recorded condition."}</p>
        {findingsOutcomes.map((outcome) => {
          const existing = initial.findings?.filter((item) => item.outcome === outcome) ?? [];
          const mixed = new Set(existing.map((item) => item.condition)).size > 1;
          return (
            <div className="detail-grid" key={outcome}>
              <label>{wording[outcome]}
                <input name={`${outcome}_pieces`} placeholder="04, 09" defaultValue={existing.map((item) => item.piece).join(", ")} />
              </label>
              <label>{hi ? "हालत" : "Condition"}
                <select name={`${outcome}_condition`} defaultValue={mixed ? "keep" : existing[0]?.condition ?? ""}>
                  <option value="">{hi ? "हालत चुनें" : "Choose a condition"}</option>
                  {mixed && <option value="keep">{hi ? "हर पीस की दर्ज हालत रखें" : "Keep each recorded condition"}</option>}
                  {Object.entries(conditions).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
                </select>
              </label>
            </div>
          );
        })}
      </details>
      <Button type="submit" disabled={disabled || !complete}>{hi ? "वापसी का प्रस्ताव जाँचें" : "Preview return proposal"}</Button>
    </form>
  );
}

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
  const tr = (en: string, hi: string) => language === "hi" ? hi : en;
  const dateTime = (value: string) => new Date(value).toLocaleString(tr("en-IN", "hi-IN"));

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
      const selectedCondition = form.get(`${outcome}_condition`);
      return numbers ? numbers.split(/[,\s]+/).map((value) => {
        const piece = /^[0-9]+$/.test(value) ? Number(value) : null;
        const existingCondition = currentFields.findings?.find((item) => item.outcome === outcome && item.piece === piece)?.condition;
        return { piece, outcome, condition: selectedCondition === "keep" ? existingCondition : selectedCondition };
      }) : [];
    });
    void prepare("return", { ...counts, reason: String(form.get("reason") ?? ""),
      rework_instruction: String(form.get("rework_instruction") ?? ""), findings });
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
  const editableReview = workflow.review?.batch_id === batch.id ? workflow.review.return_fields : undefined;
  const paymentReview = workflow.review?.batch_id === batch.id ? workflow.review.payment_fields : undefined;
  const currentFields = editableReview ?? (workflow.returnDraft?.batch_id === batch.id ? workflow.returnDraft.fields : {});
  return (
    <div className="settlement">
      <h3>{tr("Returns and wages", "वापसी और मज़दूरी")}</h3>
      <div className="detail-grid">
        {[
          [tr("Potential earnings", "संभावित कमाई"), batch.potential_paise],
          [tr("Confirmed payable", "पक्की मज़दूरी"), batch.payable_paise],
          [contractor ? tr("Confirmed payments", "पुष्टि हुए भुगतान") : tr("Confirmed received", "मिला हुआ पक्का भुगतान"), batch.received_paise],
          [contractor ? tr("Confirmed wages owed", "देने वाली पक्की मज़दूरी") : tr("Confirmed unpaid", "पक्की बकाया मज़दूरी"), batch.balance_paise],
          [tr("Conditional rework", "शर्त वाला दोबारा काम"), batch.rework_paise],
          [tr("Disputed value", "विवादित रकम"), batch.disputed_paise],
          [tr("Rejected value", "अस्वीकृत काम की रकम"), batch.rejected_paise],
        ].map(([label, paise]) => (
          <div key={label}><span className="muted">{label}</span><strong>{money(Number(paise))}</strong></div>
        ))}
      </div>
      {batch.return_confirmed && (
        <p>{outcomes.map((key) => `${labels[key]}: ${batch.outcomes[key]}`).join(" · ")}</p>
      )}
      {timeline?.pending && (
        <div className="info-note">
          <h4>{timeline.pending.kind === "return" ? tr("Return awaiting worker confirmation", "वापसी पर कामगार की पुष्टि बाकी") : tr("Awaiting worker receipt confirmation", "भुगतान मिलने पर कामगार की पुष्टि बाकी")}</h4>
          <p>
            {timeline.pending.kind === "return"
              ? outcomes.map((key) => `${labels[key]}: ${timeline.pending?.payload[key]}`).join(" · ")
              : money(Number(timeline.pending.payload.amount_paise))}
          </p>
          <p className="record-meta">{tr("Declared by", "जानकारी दी")} {batch.contractor} · {batch.id} · {dateTime(timeline.pending.at)}</p>
          {timeline.pending.kind === "payment" && <p>{tr("Reference", "संदर्भ")} · {timeline.pending.payload.reference}</p>}
          {timeline.pending.kind === "return" && <p>{tr("Issued quantity", "दिए गए पीस")} · {batch.quantity}</p>}
          {timeline.pending.payload.reason && <p>{timeline.pending.payload.reason}</p>}
          {timeline.pending.payload.rework_instruction && <p>{language === "hi" ? "दोबारा काम" : "Rework requested"} · {timeline.pending.payload.rework_instruction}</p>}
          {!contractor && !workflow.review && (
            <Button disabled={disabled} onClick={() => void prepare("review")}>
              {timeline.pending.kind === "payment" ? tr("Review payment receipt", "भुगतान की रसीद जाँचें") : tr("Review accepted work", "स्वीकृत काम जाँचें")}
            </Button>
          )}
        </div>
      )}
      {contractor && (!workflow.review || editableReview || paymentReview) && !batch.is_demo && !batch.settlement_pending && batch.acknowledgement === "acknowledged" && (
        !batch.return_confirmed ? (
          <ReturnForm key={JSON.stringify(currentFields)} batch={batch} initial={currentFields}
            disabled={disabled} hi={language === "hi"} submit={submitReturn} />
        ) : batch.balance_paise > 0 && (
          <form className="settlement-form" onSubmit={submitPayment} key={paymentReview ? workflow.review?.id : batch.id}>
            <h4>{paymentReview ? tr("Edit payment declaration", "भुगतान की जानकारी बदलें") : tr("Record payment", "भुगतान दर्ज करें")}</h4>
            <label>{tr("Amount in rupees", "रुपये में रकम")}<input name="amount" inputMode="decimal" required
              defaultValue={paymentReview ? (paymentReview.amount_paise / 100).toFixed(2) : undefined} /></label>
            <label>{tr("Payment reference", "भुगतान का संदर्भ")}<input name="reference" maxLength={80} required defaultValue={paymentReview?.reference} /></label>
            {localError && <p role="alert">{localError}</p>}
            <Button type="submit" disabled={disabled}>{tr("Review payment", "भुगतान जाँचें")}</Button>
          </form>
        )
      )}
      <div className="action-row">
        <Button variant="outline" disabled={disabled} onClick={() => {
          if (panel === "timeline") onPanel("settlement");
          else void workflow.runBatchAction({ tool: "timeline", batch_ref: batch.id });
        }}>{tr("Why this amount?", "इतनी रकम क्यों?")}</Button>
        {batch.received_paise > 0 && (
          <Button variant="outline" disabled={disabled} onClick={() => void workflow.runBatchAction({ tool: "receipt", batch_ref: batch.id })}>
            {tr("Preview WhatsApp receipt", "WhatsApp रसीद जाँचें")}
          </Button>
        )}
      </div>
      {panel === "timeline" && (
        <section className="settlement-subpanel wage-timeline" aria-label="Batch timeline">
          <h4>{tr("Batch timeline", "बैच की घटनाएँ")}</h4>
          <p>{batch.quantity} pieces × {money(batch.rate_paise)} = {money(batch.potential_paise)} potential</p>
          {loadFailed && <p>Timeline unavailable. Refresh the dashboard to try again.</p>}
          <ol>
            {timeline?.events.map((event, index) => (
              <li key={index}>
                <strong>{eventNames[event.type] || event.type}</strong>
                <small>{event.actor} · {dateTime(event.at)}</small>
                {event.photo_labels && <p>{event.photo_labels.map((label) => label ?? tr("Unlabelled photo", "बिना लेबल की फ़ोटो")).join(", ")}</p>}
                {event.details && <p lang={language}>{event.details[language]}</p>}
                {event.reason && <p>{event.reason}</p>}
                {event.rework_instruction && <p>{language === "hi" ? "दोबारा काम" : "Rework requested"} · {event.rework_instruction}</p>}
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
