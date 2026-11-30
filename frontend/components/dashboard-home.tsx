import { Camera, ChevronRight, ClipboardCheck, FileCheck2, Wallet } from "lucide-react";
import { money, type Batch, type Dashboard } from "@/lib/api";

type OpenBatch = (batch: Batch, panel?: "settlement" | "evidence") => void;

export function WorkspaceInbox({ data, worker, hi, hasDraft, onDraft, onOpen }: {
  data: Dashboard | null; worker: boolean; hi: boolean; hasDraft: boolean; onDraft: () => void; onOpen: OpenBatch;
}) {
  const tr = (en: string, hindi: string) => hi ? hindi : en;
  const tasks = (data?.batches ?? []).flatMap((batch) => {
    const evidenceCount = data?.awaiting_evidence[batch.id] ?? 0;
    const entries = [];
    if (worker && batch.settlement_pending) {
      entries.push({
        id: "review", icon: batch.settlement_pending === "return" ? ClipboardCheck : Wallet,
        label: batch.settlement_pending === "return"
          ? tr("Review accepted pieces", "स्वीकृत पीस जाँचें")
          : tr("Confirm payment received", "भुगतान मिलने की पुष्टि करें"),
        open: () => onOpen(batch),
      });
    }
    if (!worker && batch.acknowledgement === "pending") {
      entries.push({ id: "terms", icon: FileCheck2, label: tr("Review shared terms", "साझा शर्तें जाँचें"), open: () => onOpen(batch) });
    }
    if (!worker && evidenceCount > 0) {
      entries.push({ id: "evidence", icon: Camera,
        label: tr(`Acknowledge photos (${evidenceCount})`, `फ़ोटो देखने की पुष्टि करें (${evidenceCount})`),
        open: () => onOpen(batch, "evidence") });
    }
    if (!worker && !batch.is_demo && batch.acknowledgement === "acknowledged" && !batch.settlement_pending) {
      if (!batch.return_confirmed) {
        entries.push({ id: "return", icon: ClipboardCheck, label: tr("Record a return when inspected", "जाँच के बाद वापसी दर्ज करें"), open: () => onOpen(batch) });
      } else if (batch.balance_paise > 0) {
        entries.push({ id: "payment", icon: Wallet, label: tr("Record payment", "भुगतान दर्ज करें"), open: () => onOpen(batch) });
      }
    }
    return entries.map((task) => ({ ...task, batch }));
  });
  const waiting = (data?.batches ?? []).filter((batch) => worker
    ? batch.acknowledgement === "pending"
    : Boolean(batch.settlement_pending));
  return (
    <div className="inbox-grid">
      <section className="panel">
        <h2>{tr("Needs your attention", "आपकी कार्रवाई बाकी")}</h2>
        <div className="task-list">
          {worker && hasDraft && <button type="button" className="task-row" onClick={onDraft}>
            <FileCheck2 size={20} /><span><strong>{tr("Continue your work draft", "काम का मसौदा पूरा करें")}</strong></span><ChevronRight size={17} />
          </button>}
          {tasks.map(({ id, batch, icon: Icon, label, open }) => <button type="button" className="task-row" key={`${batch.id}-${id}`} onClick={open}>
            <Icon size={20} /><span><strong>{label}</strong><small>{batch.id} · {batch.item} · {worker ? batch.contractor : batch.worker}</small></span><ChevronRight size={17} />
          </button>)}
          {!tasks.length && !(worker && hasDraft) && <p className="muted">{tr("No actions waiting for you.", "अभी आपके लिए कोई कार्रवाई बाकी नहीं है।")}</p>}
        </div>
      </section>
      <section className="panel">
        <h2>{worker ? tr("Waiting on the contractor", "ठेकेदार की पुष्टि बाकी") : tr("Waiting on the worker", "कामगार की पुष्टि बाकी")}</h2>
        <div className="task-list">
          {waiting.map((batch) => <button type="button" className="task-row" key={batch.id} onClick={() => onOpen(batch)}>
            <FileCheck2 size={20} /><span><strong>{batch.id} · {batch.item}</strong>
              <small>{worker ? batch.contractor : batch.settlement_pending === "payment"
                ? tr("Receipt confirmation pending", "भुगतान मिलने की पुष्टि बाकी")
                : tr("Return confirmation pending", "वापसी की पुष्टि बाकी")}</small></span>
            <ChevronRight size={17} />
          </button>)}
          {!waiting.length && <p className="muted">{tr("No responses pending.", "कोई जवाब बाकी नहीं है।")}</p>}
        </div>
        {(data?.totals.unresolved_paise ?? 0) > 0 && <p className="info-note">
          {tr("Conditional rework and disputes", "शर्त वाला दोबारा काम और विवाद")}{` · ${money(data?.totals.unresolved_paise ?? 0)}`}
        </p>}
      </section>
    </div>
  );
}
