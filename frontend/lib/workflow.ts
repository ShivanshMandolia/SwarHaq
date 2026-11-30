"use client";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Batch, type User } from "./api";
import { batchPanels, sections, type ActionRequest, type BatchPanel, type ClientAction, type PhotoStep, type Section } from "./client-actions";
import { connectionIssue, type Guidance, type Language } from "./guidance";
import { useSpeechGuidance } from "./speech";
import { isPromptEcho } from "./voice-input";

const refreshIssue: Guidance = {
  text: {
    en: "The dashboard did not refresh. Use Refresh to load current records.",
    hi: "डैशबोर्ड रीफ़्रेश नहीं हुआ। मौजूदा रिकॉर्ड के लिए रीफ़्रेश दबाएं।",
  },
};
export type Fields = {
  batch_id?: string;
  contractor_id?: string;
  item?: string;
  quantity?: number;
  rate_paise?: number;
  issued_date?: string | null;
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
  guidance: Guidance;
  potential_paise: number;
  batch_id?: string;
};
type BatchControl = {
  tool: "balance" | "timeline" | "receipt" | "evidence_lookup" | "evidence_capture" | "discrepancies" | "private_review";
  batch_ref: string;
  photo_id?: string;
  piece?: number;
};
export type HistoryFilter = {
  metric: "all" | "issued" | "returned" | "accepted" | "received" | "due" | "pending" | "rates" | "peak"
    | "active" | "next_due" | "remaining" | "latest_rate" | "payment_sources" | "rework" | "rejected"
    | "batches" | "workers" | "pending_returns" | "pending_payments" | "photos" | "pending_photos";
  start?: string;
  end?: string;
  item?: string;
  contractor?: string;
  worker?: string;
  status?: "private" | "shared" | "pending" | "acknowledged" | "declined";
};
export type ReturnFields = Partial<Record<"accepted" | "rework" | "rejected" | "disputed", number>> & {
  reason?: string;
  rework_instruction?: string;
  findings?: { piece: number; outcome: "rework" | "rejected" | "disputed"; condition: "stain" | "tear" | "defect" | "other" }[];
};
export type Result = {
  draft?: Draft | null;
  response_text?: string;
  batch?: Batch;
  ai_status?: string;
  guidance?: Guidance;
  navigation?: Section;
  panel?: BatchPanel;
  client_action?: ClientAction;
  evidence?: { id: string };
  return_draft?: { batch_id: string; fields: ReturnFields } | null;
  confirmation_required?: boolean;
  end_voice_session?: boolean;
  conversation?: {
    reply: Guidance;
    speech: Guidance;
    language: Language;
    status: string;
    clarification: string | null;
    approval_required: boolean;
    phrasing: string;
  };
  history?: { metric: string; batch_ids: string[]; batch_count: number }[];
  tour_active?: boolean;
  review?: {
    id: string;
    guidance: Guidance;
    negative_label?: string;
    batch_id?: string;
    photos?: { id: string; label: string | null; condition: "stain" | "tear" | "defect" | "other"; notes: string }[];
    return_fields?: ReturnFields;
    findings?: { label: string; outcome: string; condition: string }[];
  } | null;
};

export function useWorkflow(
  user: User | null,
  refresh: () => Promise<void>,
  onBatch: (batch: Batch, panel?: BatchPanel, evidenceId?: string) => void,
  onNavigate: (section: Section) => void,
  diagnosticsEnabled = false,
  selectedBatch?: string,
  selectedPhoto?: string,
  screen?: string,
  batchPanel?: string,
) {
  const speech = useSpeechGuidance(user?.id, diagnosticsEnabled);
  const { announce, clear } = speech;
  const [thread, setThread] = useState(""),
    [tourActive, setTourActive] = useState(false),
    [draft, setDraft] = useState<Draft | null>(null),
    [review, setReview] = useState<Result["review"]>(null),
    [returnDraft, setReturnDraft] = useState<Result["return_draft"]>(null),
    [refreshFailed, setRefreshFailed] = useState(false),
    [aiStatus, setAiStatus] = useState<string>(),
    [busy, setBusy] = useState(false),
    [voiceEnded, setVoiceEnded] = useState(0),
    [languagePreference, setLanguagePreference] = useState<Language | "auto">("auto"),
    [history, setHistory] = useState<Result["history"]>(),
    [clientBusy, setClientBusy] = useState(false),
    [clientAction, setClientAction] = useState<ActionRequest | null>(null),
    [command, setCommand] = useState("");
  const retry = useRef<{ fingerprint: string; id: string } | null>(null);
  const activeRequest = useRef(false);
  const session = useRef(0);
  const navigation = useRef(0);
  const actionSequence = useRef(0);
  const activeClient = useRef(false);
  const readback = useRef<Guidance | null>(null);
  const photoStep = useRef<PhotoStep | null>(null);
  const photoReadback = useRef<{ token: string; guidance: Guidance } | null>(null);
  const photoSet = useRef<{ batch: string; ids: string[] } | null>(null);

  function reset() {
    session.current++;
    navigation.current++;
    activeRequest.current = false;
    clear();
    setDraft(null);
    setReview(null);
    setReturnDraft(null);
    setCommand("");
    setBusy(false);
    updateClientBusy(false);
    setClientAction(null);
    setRefreshFailed(false);
    setAiStatus(undefined);
    setHistory(undefined);
    setTourActive(false);
    readback.current = null;
    photoStep.current = null;
    photoReadback.current = null;
    photoSet.current = null;
    retry.current = null;
  }

  useEffect(() => {
    reset();
    if (!user) {
      setThread("");
      return;
    }
    const key = `swarhaq-thread-${user.id}`;
    const preference = localStorage.getItem(`swarhaq-reply-language-${user.id}`);
    setLanguagePreference(preference === "hi" || preference === "en" ? preference : "auto");
    const id = sessionStorage.getItem(key) || crypto.randomUUID();
    sessionStorage.setItem(key, id);
    setThread(id);
    const current = session.current;
    const view = navigation.current;
    api<Result>(`/voice/threads/${id}`)
      .then((r) => {
        if (current !== session.current) return;
        if (r.review && view === navigation.current) {
          receive(r, true);
        } else if (r.draft) {
          const recovered = r.draft;
          if (!activeRequest.current) {
            setDraft((previous) => previous ?? recovered);
          }
          if (view === navigation.current) receive({ ...r, guidance: recovered.guidance }, true);
        } else {
          api<Guidance>("/guidance/navigation/work")
            .then((guidance) => {
              if (current === session.current && view === navigation.current)
                announce(guidance);
            })
            .catch(() => {});
        }
      })
      .catch(() => {});
  }, [user?.id]);

  function receive(result: Result, announceResponse: boolean, keepCapture = false) {
    if (result.draft !== undefined) setDraft(result.draft);
    if (result.review !== undefined) setReview(result.review);
    if (result.return_draft !== undefined) setReturnDraft(result.return_draft);
    else if (result.review) setReturnDraft(null);
    if (!announceResponse) return;
    setHistory(result.history);
    if (result.tour_active !== undefined || result.end_voice_session) setTourActive(!!result.tour_active);
    if (result.end_voice_session) setVoiceEnded((value) => value + 1);
    if (result.navigation && sections.includes(result.navigation)) onNavigate(result.navigation);
    if (result.batch)
      onBatch(result.batch, keepCapture ? "capture" : result.panel && batchPanels.includes(result.panel) ? result.panel : undefined,
        keepCapture ? undefined : result.evidence?.id);
    if (result.ai_status && result.ai_status !== "explicit") setAiStatus(result.ai_status);
    const action = result.client_action;
    setClientAction(null);
    switch (action?.type) {
      case "language":
        if (action.language === "en" || action.language === "hi")
          changeLanguagePreference(action.language);
        break;
      case "replay":
      case "read_details": {
        const played = action.type === "replay" ? speech.replay() : speech.readLatestDetails();
        if (!played)
          announce({ text: { en: "There is no matching response to read yet.", hi: "अभी सुनने के लिए कोई जवाब उपलब्ध नहीं है।" } });
        break;
      }
      case "camera_open":
      case "camera_capture":
      case "camera_close":
      case "photo_save":
      case "photo_step":
      case "whatsapp_prepare":
        setClientAction({ id: ++actionSequence.current, action });
        break;
    }
    if (result.conversation && languagePreference === "auto" && action?.type !== "language" && speech.language !== result.conversation.language)
      speech.changeLanguage(result.conversation.language, false);
    const guidance = result.conversation?.speech ?? result.guidance;
    if (guidance && !keepCapture) {
      const requiresReadback = Boolean(guidance.details && (
        result.confirmation_required ?? (Boolean(result.review) || result.draft?.status === "ready")
      ));
      readback.current = requiresReadback ? guidance : null;
      announce(guidance, false, result.conversation?.reply, requiresReadback);
    }
  }

  function changeLanguagePreference(value: Language | "auto") {
    setLanguagePreference(value);
    if (user) localStorage.setItem(`swarhaq-reply-language-${user.id}`, value);
    if (value !== "auto") speech.changeLanguage(value);
  }

  function updateClientBusy(value: boolean) {
    activeClient.current = value;
    setClientBusy(value);
  }

  function reportError(error: unknown) {
    announce(
      error instanceof ApiError && error.guidance
        ? error.guidance
        : connectionIssue,
      true,
    );
  }

  async function guideScreen(section: string) {
    const id = ++navigation.current;
    speech.allowNext();
    clear();
    try {
      const guidance = await api<Guidance>(`/guidance/navigation/${section}`);
      if (id === navigation.current) announce(guidance);
    } catch (error) {
      if (id === navigation.current) reportError(error);
    }
  }
  async function mutate(
    path: string,
    body: Record<string, unknown>,
    method = "POST",
    keepCapture = false,
  ) {
    if (activeRequest.current) return null;
    activeRequest.current = true;
    const current = session.current;
    const view = ++navigation.current;
    speech.allowNext();
    const fingerprint = JSON.stringify({ path, body, method });
    if (retry.current?.fingerprint !== fingerprint)
      retry.current = { fingerprint, id: crypto.randomUUID() };
    setBusy(true);
    setRefreshFailed(false);
    try {
      const result = await api<Result>(path, {
        method,
        body: JSON.stringify({ ...body, request_id: retry.current.id }),
      });
      if (current !== session.current) return null;
      receive(result, view === navigation.current, keepCapture);
      retry.current = null;
      try {
        if (path !== "/voice/turn" || result.conversation?.status === "operation_completed") await refresh();
      } catch {
        if (current === session.current) setRefreshFailed(true);
      }
      return result;
    } catch (e) {
      if (current === session.current && view === navigation.current)
        reportError(e);
      return null;
    } finally {
      if (current === session.current) {
        activeRequest.current = false;
        setBusy(false);
      }
    }
  }
  async function send(
    text = command,
    submission: "manual" | "auto" | "decision" | "live" | "wispr" = "manual",
    batchControl?: BatchControl,
    historyFilter?: HistoryFilter,
    tourControl?: "next" | "stop",
  ) {
    if (!text.trim() || !thread || activeRequest.current) return;
    const step = batchPanel === "capture" && !batchControl && !historyFilter && !tourControl && submission !== "decision"
      ? photoStep.current : null;
    const lastPrompt = speech.message?.guidance.text[speech.language];
    if (step && submission === "live" && lastPrompt && isPromptEcho(text, lastPrompt)) return;
    const exactPhoto = photoReadback.current;
    const heard = speech.heardReview(step?.stage === "review"
      ? exactPhoto?.token === step.token ? exactPhoto.guidance : null
      : readback.current);
    speech.prepareForTurn();
    const result = await mutate("/voice/turn", {
      text,
      thread_id: thread,
      reply_language: languagePreference,
      ...(batchControl ? { batch_control: batchControl } : {}),
      ...(historyFilter ? { history_filter: historyFilter } : {}),
      ...(tourControl ? { tour_control: tourControl } : {}),
      ...(selectedBatch ? { selected_batch: selectedBatch } : {}),
      ...(selectedPhoto ? { selected_photo: selectedPhoto } : {}),
      ...(selectedBatch && photoSet.current?.batch === selectedBatch && photoSet.current.ids.length
        ? { recent_photo_ids: photoSet.current.ids } : {}),
      ...(screen ? { screen } : {}),
      ...(selectedBatch && batchPanel ? { batch_panel: batchPanel } : {}),
      ...(step ? { photo_step: step } : {}),
      ...(submission === "auto" || submission === "live" || submission === "wispr" ? { auto_submitted: true } : {}),
      ...(submission === "live" || submission === "wispr" ? { voice_input: submission, heard_review: heard } : {}),
      ...(submission === "decision" ? { explicit_decision: true } : {}),
      ...(review ? { review_id: review.id } : {}),
      ...(draft && !["committed", "cancelled"].includes(draft.status)
        ? { draft_id: draft.id, expected_version: draft.version }
        : {}),
    });
    if (result) setCommand("");
  }
  async function reloadDraft() {
    if (!draft) return;
    const id = ++navigation.current;
    speech.allowNext();
    try {
      const current = await api<Draft>(`/drafts/${draft.id}`);
      if (id !== navigation.current) return;
      setDraft(current);
      receive({ draft: current, guidance: current.guidance, confirmation_required: !review && current.status === "ready" }, true);
    } catch (e) {
      if (id === navigation.current) reportError(e);
    }
  }
  return {
    thread,
    draft,
    review,
    returnDraft,
    speech,
    history,
    tourActive,
    voiceEnded,
    languagePreference,
    changeLanguagePreference,
    refreshNotice: refreshFailed ? refreshIssue.text[speech.language] : null,
    aiStatus,
    busy,
    clientBusy,
    clientAction,
    consumeClientAction: (id: number) => setClientAction((current) => current?.id === id ? null : current),
    setPhotoStep: (step: PhotoStep | null) => {
      photoStep.current = step;
      if (photoReadback.current?.token !== step?.token) photoReadback.current = null;
    },
    announcePhotoReview: (token: string, guidance: Guidance) => {
      photoReadback.current = { token, guidance };
      announce(guidance, false, guidance, true);
    },
    updateClientBusy,
    acceptsVoiceTurn: () => !!thread && !activeRequest.current && !activeClient.current && !speech.isActive(),
    pendingVoiceReview: () => readback.current,
    readDraftDetails: (current: Draft) => speech.readDetails(
      !review && readback.current && current.id === draft?.id && current.version === draft.version
        ? readback.current : current.guidance,
    ),
    command,
    setCommand,
    reset,
    reportError,
    guideScreen,
    mutate,
    startPhotoSet: (batch: string) => { photoSet.current = { batch, ids: [] }; },
    saveEvidence: async (path: string, fields: Record<string, unknown>) => {
      const result = await mutate(path, fields, "POST", true);
      const set = photoSet.current;
      if (set && result?.batch?.id === set.batch && result.evidence && !set.ids.includes(result.evidence.id))
        set.ids.push(result.evidence.id);
      return result;
    },
    send,
    runBatchAction: (action: BatchControl) => send(action.tool, "manual", action),
    searchHistory: (filter: HistoryFilter) => send("search work records", "manual", undefined, filter),
    continueTour: (action: "next" | "stop") => send("guided tour", "manual", undefined, undefined, action),
    reloadDraft,
  };
}
export type Workflow = ReturnType<typeof useWorkflow>;
