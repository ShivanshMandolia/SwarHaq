"use client";
import { useEffect, useRef, useState } from "react";
import { api, type Batch, type User } from "./api";
export type Fields = {
  batch_id?: string;
  contractor_id?: string;
  item?: string;
  quantity?: number;
  rate_paise?: number;
  due_date?: string;
  material_notes?: string;
  visibility?: "private" | "shared";
};
export type Draft = {
  id: string;
  version: number;
  status: string;
  fields: Fields;
  missing: string[];
  readback: string;
  potential_paise: number;
  batch_id?: string;
};
export type Result = {
  draft?: Draft | null;
  response_text?: string;
  batch?: Batch;
  interpretation?: string;
};

export function useWorkflow(
  user: User | null,
  refresh: () => Promise<void>,
  onBatch: (batch: Batch) => void,
) {
  const [thread, setThread] = useState(""),
    [draft, setDraft] = useState<Draft | null>(null),
    [message, setMessage] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [command, setCommand] = useState("");
  const retry = useRef<{ fingerprint: string; id: string } | null>(null);
  useEffect(() => {
    setDraft(null);
    setMessage("");
    setError("");
    setCommand("");
    retry.current = null;
    if (!user) {
      setThread("");
      return;
    }
    const key = `swarhaq-thread-${user.id}`;
    const id = sessionStorage.getItem(key) || crypto.randomUUID();
    sessionStorage.setItem(key, id);
    setThread(id);
    let active = true;
    api<Result>(`/voice/threads/${id}`)
      .then((r) => {
        if (active) setDraft(r.draft || null);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [user?.id]);
  function receive(result: Result) {
    if (result.draft !== undefined) setDraft(result.draft);
    setMessage(
      [
        result.draft && result.response_text === result.draft.readback
          ? "Draft ready. Review the exact terms below, then send haan or nahi."
          : result.response_text,
        result.interpretation === "AI unavailable; supported parser used"
          ? result.interpretation
          : "",
      ]
        .filter(Boolean)
        .join(" "),
    );
    if (result.batch) onBatch(result.batch);
  }
  async function mutate(
    path: string,
    body: Record<string, unknown>,
    method = "POST",
  ) {
    if (busy) return null;
    const fingerprint = JSON.stringify({ path, body, method });
    if (retry.current?.fingerprint !== fingerprint)
      retry.current = { fingerprint, id: crypto.randomUUID() };
    setBusy(true);
    setError("");
    try {
      const result = await api<Result>(path, {
        method,
        body: JSON.stringify({ ...body, request_id: retry.current.id }),
      });
      receive(result);
      retry.current = null;
      try {
        await refresh();
      } catch {
        setError(
          "Your action was saved. The dashboard could not refresh; use Refresh to load current records.",
        );
      }
      return result;
    } catch (e) {
      setError((e as Error).message);
      return null;
    } finally {
      setBusy(false);
    }
  }
  async function send(text = command) {
    if (!text.trim() || !thread) return;
    if (typeof speechSynthesis !== "undefined") speechSynthesis.cancel();
    const result = await mutate("/voice/turn", {
      text,
      thread_id: thread,
      ...(draft && !["committed", "cancelled"].includes(draft.status)
        ? { draft_id: draft.id, expected_version: draft.version }
        : {}),
    });
    if (result) setCommand("");
  }
  async function reloadDraft() {
    if (!draft) return;
    try {
      const current = await api<Draft>(`/drafts/${draft.id}`);
      setDraft(current);
      setError("");
      setMessage("Latest draft loaded. Review before confirming.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return {
    thread,
    draft,
    message,
    error,
    busy,
    command,
    setCommand,
    receive,
    mutate,
    send,
    reloadDraft,
  };
}
export type Workflow = ReturnType<typeof useWorkflow>;
