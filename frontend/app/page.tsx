"use client";
import { useEffect, useState } from "react";
import {
  AudioLines,
  BriefcaseBusiness,
  Wallet,
  FolderHeart,
  CircleHelp,
  LogOut,
  LockKeyhole,
  Check,
  Clock3,
  Plus,
  ChevronRight,
  ShieldCheck,
  Users,
  PackageCheck,
  RefreshCw,
  Scissors,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  NewBatch,
  DraftReview,
  BatchActions,
  Composer,
  WorkHistory,
} from "@/components/batch-workflow";
import { useWorkflow } from "@/lib/workflow";
import { SpeechMessage } from "@/components/speech-output";
import { SettlementPanel } from "@/components/settlement-panel";
import { EvidencePanel, conditions } from "@/components/evidence-panel";
import {
  api,
  money,
  type Batch,
  type User,
  type Dashboard,
  type Capabilities,
} from "@/lib/api";

export default function Home() {
  const [user, setUser] = useState<User | null>(null),
    [ready, setReady] = useState(false),
    [data, setData] = useState<Dashboard | null>(null),
    [caps, setCaps] = useState<Capabilities | null>(null);
  const [tab, setTab] = useState("work"),
    [selected, setSelected] = useState<Batch | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [email, setEmail] = useState("worker@swarhaq.demo"),
    [password, setPassword] = useState("WorkerDemo123!");
  const [showNew, setShowNew] = useState(false);
  const [panel, setPanel] = useState("settlement");
  const [evidenceRevision, setEvidenceRevision] = useState(0);
  const [focusPhoto, setFocusPhoto] = useState("");
  const workflow = useWorkflow(
    user,
    refresh,
    (batch, nextPanel, evidenceId) => {
      setSelected(batch);
      setPanel(nextPanel || "settlement");
      setFocusPhoto(evidenceId || "");
      setEvidenceRevision((current) => current + 1);
      setTab("work");
      setShowNew(false);
    },
    showSection,
    caps?.voice_diagnostics === true,
    selected?.id,
    focusPhoto || undefined,
    tab,
    panel,
  );

  useEffect(() => {
    const action = workflow.clientAction?.action.type;
    if (!workflow.busy && (!selected || panel !== "capture") &&
        (action === "camera_close" || action === "photo_save")) {
      workflow.speech.announce({ text: {
        en: "Start with open camera and the batch ID. You can also open the evidence form.",
        hi: "पहले कैमरा खोलो और बैच नंबर कहें। आप साक्ष्य फ़ॉर्म भी खोल सकते हैं।",
      } }, true);
    }
  }, [workflow.clientAction, workflow.busy, selected?.id, panel]);

  function showSection(section: string) {
    if (section === "back") {
      if (showNew) setShowNew(false);
      else if (selected && panel !== "settlement") setPanel("settlement");
      else if (selected) setSelected(null);
      else setTab("work");
      return;
    }
    if (section === "new") {
      if (user?.role === "worker") {
        setSelected(null);
        setTab("work");
        setShowNew(true);
      }
      return;
    }
    setTab(section);
    setSelected(null);
    setShowNew(false);
    requestAnimationFrame(() => document.getElementById("main")?.focus());
  }
  async function refresh() {
    const current = await api<Dashboard>("/dashboard");
    setData(current);
    setEvidenceRevision((value) => value + 1);
    setSelected((previous) =>
      previous
        ? current.batches.find((b) => b.id === previous.id) || null
        : null,
    );
    setCaps(await api("/capabilities"));
  }
  useEffect(() => {
    api<User>("/auth/me")
      .then(async (u) => {
        setUser(u);
        await refresh();
      })
      .catch(() => {})
      .finally(() => setReady(true));
  }, []);
  async function login(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      setUser(
        await api("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        }),
      );
      await refresh();
      window.scrollTo({ top: 0 });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function logout() {
    workflow.reset();
    try {
      await api("/auth/logout", { method: "POST" });
    } catch (error) {
      workflow.reportError(error);
      return;
    }
    if (user) sessionStorage.removeItem(`swarhaq-thread-${user.id}`);
    setUser(null);
    setData(null);
    setSelected(null);
    setTab("work");
    setShowNew(false);
    setError("");
  }
  const worker = user?.role === "worker";
  const nav = worker
    ? [
        {
          id: "work",
          label: "My Work",
          hi: "मेरा काम",
          icon: BriefcaseBusiness,
        },
        { id: "money", label: "My Money", hi: "मेरा हिसाब", icon: Wallet },
        {
          id: "records",
          label: "My Records",
          hi: "मेरे रिकॉर्ड",
          icon: FolderHeart,
        },
        { id: "help", label: "Help & Review", hi: "मदद", icon: CircleHelp },
      ]
    : [
        {
          id: "work",
          label: "Issued Work",
          hi: "दिया हुआ काम",
          icon: BriefcaseBusiness,
        },
        {
          id: "pending",
          label: "Acknowledgements",
          hi: "पुष्टि बाकी",
          icon: PackageCheck,
        },
        { id: "workers", label: "Workers", hi: "कारीगर", icon: Users },
        { id: "money", label: "Payments", hi: "हिसाब", icon: Wallet },
        { id: "help", label: "Help & Review", hi: "मदद", icon: CircleHelp },
      ];
  if (!ready)
    return (
      <main className="loading">
        <AudioLines size={36} />
        <p>Opening your workspace…</p>
      </main>
    );
  if (!user)
    return (
      <main className="login-page">
        <section className="login-story">
          <Brand />
          <div className="story-body">
            <span className="eyebrow">HAR KAAM KA HISAAB</span>
            <h1>
              Your work.
              <br />
              Your record.
              <br />
              <em>Your voice.</em>
            </h1>
            <p>
              A little more clarity for every piece you make. Keep your work,
              agreed rates and shared records together.
            </p>
            <div className="story-promise">
              <ShieldCheck />
              Your records stay in your hands.
            </div>
          </div>
          <span className="story-foot">
            Built for the people behind every stitch.
          </span>
        </section>
        <section className="login-panel">
          <div className="login-form">
            <span className="pill">FICTIONAL DEMO WORKSPACE</span>
            <h2>Welcome to SwarHaq</h2>
            <p className="muted">
              Choose a demo account to explore your workspace.
            </p>
            <div className="account-choices">
              {["worker", "contractor"].map((role) => (
                <button
                  key={role}
                  className={
                    email.startsWith(role)
                      ? "account-choice active"
                      : "account-choice"
                  }
                  onClick={() => {
                    setEmail(`${role}@swarhaq.demo`);
                    setPassword(
                      role === "worker"
                        ? "WorkerDemo123!"
                        : "ContractorDemo123!",
                    );
                  }}
                >
                  {role === "worker" ? <Scissors /> : <BriefcaseBusiness />}
                  <strong>
                    {role === "worker" ? "I’m a worker" : "I’m a contractor"}
                  </strong>
                  <small>
                    {role === "worker"
                      ? "Shabana’s workspace"
                      : "Aslam’s workspace"}
                  </small>
                </button>
              ))}
            </div>
            <form onSubmit={login}>
              <label>
                Email
                <input
                  type="email"
                  required
                  autoComplete="username"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <label>
                Password
                <input
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}
              <Button type="submit" disabled={busy} className="w-full">
                {busy ? "Signing in…" : "Open my workspace"}
              </Button>
            </form>
            <p className="login-note">
              <LockKeyhole size={16} />
              Separate accounts. Private records. No API key needed.
            </p>
          </div>
        </section>
      </main>
    );
  const t = data?.totals || {};
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <Brand />
        <div className="workspace-label">
          {worker ? "WORKER WORKSPACE" : "CONTRACTOR WORKSPACE"}
        </div>
        <nav aria-label="Main navigation">
          {nav.map((n) => (
            <button
              key={n.id}
              aria-current={tab === n.id ? "page" : undefined}
              className={`nav-item ${tab === n.id ? "active" : ""}`}
              onClick={() => {
                showSection(n.id);
                void workflow.guideScreen(n.id);
              }}
            >
              <n.icon size={21} />
              <span>
                {n.label}
                <small lang="hi">{n.hi}</small>
              </span>
              {n.id === "pending" && !!data?.pending_count && (
                <span className="nav-count">{data.pending_count}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="private-note">
            <ShieldCheck size={21} />
            <strong>
              {worker ? "Your record, your choice" : "Shared with permission"}
            </strong>
            <p>
              {worker
                ? "Only records you choose to share can be seen by your contractor."
                : "You see only work explicitly shared with your account."}
            </p>
          </div>
          <div className="profile">
            <span className="avatar">{user.name[0]}</span>
            <span>
              <strong>{user.name}</strong>
              <small>{worker ? "Worker" : "Contractor"} · Demo</small>
            </span>
            <button aria-label="Sign out" onClick={logout}>
              <LogOut size={19} />
            </button>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <span className="mobile-brand">
            SwarHaq <AudioLines size={20} />
          </span>
          <span className="breadcrumb">
            My workspace <span>/</span> {nav.find((n) => n.id === tab)?.label}
          </span>
          <span className="demo-indicator">Fictional demo data</span>
          <button
            className="mobile-logout"
            aria-label="Sign out"
            onClick={logout}
          >
            <LogOut size={19} />
          </button>
        </header>
        <main id="main" className="main-content" tabIndex={-1}>
          <div className="page-heading">
            <div>
              <span className="eyebrow">
                {worker ? "A LITTLE CLARITY, EVERY DAY" : "A CLEARER HANDOVER"}
              </span>
              <h1>
                {selected
                  ? `Batch ${selected.id}`
                  : tab === "work"
                    ? `${worker ? "Namaste, Shabana" : "Hello, Aslam"}.`
                    : nav.find((n) => n.id === tab)?.label}
              </h1>
              <p className="muted">
                {selected
                  ? "Your work terms, all in one place."
                  : worker
                    ? "Your hard work deserves a clear record."
                    : "Keep shared work and acknowledgements in view."}
              </p>
            </div>
            <Button
              variant="outline"
              onClick={() => {
                workflow.speech.allowNext();
                void refresh().catch(workflow.reportError);
              }}
            >
              <RefreshCw size={16} />
              Refresh
            </Button>
          </div>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <SpeechMessage
            speech={workflow.speech}
            detailsInDraft={
              !showNew &&
              !workflow.review &&
              worker &&
              workflow.draft?.status === "ready" &&
              workflow.draft.guidance.details?.en ===
                workflow.speech.message?.guidance.details?.en
            }
          />
          {workflow.tourActive && (
            <div className="action-row" aria-label={workflow.speech.language === "hi" ? "वेबसाइट की सैर" : "Guided tour"}>
              <Button type="button" disabled={workflow.busy} onClick={() => void workflow.continueTour("next")}>
                {workflow.speech.language === "hi" ? "आगे" : "Next section"}
              </Button>
              <Button type="button" variant="outline" disabled={workflow.busy} onClick={() => void workflow.continueTour("stop")}>
                {workflow.speech.language === "hi" ? "सैर रोकें" : "End tour"}
              </Button>
            </div>
          )}
          {workflow.review && (
            <section
              className="panel"
              lang={workflow.speech.language}
              aria-labelledby="saved-batch-review"
            >
              <h2 id="saved-batch-review">
                {workflow.review.photos ? (workflow.speech.language === "hi" ? "साझा करने से पहले फ़ोटो जाँचें" : "Review photos to share") :
                 workflow.review.return_fields ? (workflow.speech.language === "hi" ? "वापसी प्रस्ताव की समीक्षा" : "Review return proposal") :
                 workflow.speech.language === "hi"
                  ? "बैच की समीक्षा बाकी है"
                  : "Batch review awaiting confirmation"}
              </h2>
              {workflow.review.guidance.text.en !==
                workflow.speech.message?.guidance.text.en && (
                <SpeechMessage
                  speech={workflow.speech}
                  message={{ guidance: workflow.review.guidance, error: false }}
                />
              )}
              {workflow.review.findings?.map((item) => (
                <p key={item.label}>{item.label} · {item.outcome} · {conditions[item.condition as keyof typeof conditions]}</p>
              ))}
              {workflow.review.photos && workflow.review.batch_id && (
                <div className="detail-grid">
                  {workflow.review.photos.map((photo) => (
                    <figure key={photo.id}>
                      <img className="evidence-image" src={`/api/batches/${workflow.review!.batch_id}/evidence/${photo.id}/photo`}
                        alt={photo.label ?? "Unlabelled evidence photo"} />
                      <figcaption>{photo.label || (workflow.speech.language === "hi" ? "बिना लेबल की फ़ोटो" : "Unlabelled photo")} · {conditions[photo.condition]}</figcaption>
                      {photo.notes && <p>{photo.notes}</p>}
                    </figure>
                  ))}
                </div>
              )}
              <div className="action-row">
                <Button
                  disabled={workflow.busy || !workflow.review.guidance.details}
                  onClick={() => workflow.send("haan", "decision")}
                >
                  {workflow.review.photos ? (workflow.speech.language === "hi" ? "सभी चुनी हुई फ़ोटो साझा करें" : "Share selected photos") :
                   workflow.review.return_fields ? (workflow.speech.language === "hi" ? "कामगार को वापसी प्रस्ताव भेजें" : "Send return proposal") :
                   workflow.speech.language === "hi"
                    ? "हाँ, पुष्टि करें"
                    : "Yes, confirm review"}
                </Button>
                {!workflow.review.photos && <Button
                  variant="outline"
                  disabled={workflow.busy}
                  onClick={() => {
                    const formField = document.querySelector<HTMLElement>(".detail form input:not([type=hidden]), .detail form select, .detail form textarea");
                    (formField ?? document.getElementById("command"))?.focus();
                  }}
                >
                  {workflow.speech.language === "hi" ? "बदलाव करें" : "Edit"}
                </Button>}
                <Button
                  variant="outline"
                  disabled={workflow.busy}
                  onClick={() => workflow.send("nahi", "decision")}
                >
                  {workflow.review.negative_label
                    ? workflow.speech.language === "hi" ? "प्रस्ताव अस्वीकार करें" : workflow.review.negative_label
                    : workflow.speech.language === "hi" ? "समीक्षा रद्द करें" : "Cancel review"}
                </Button>
                {workflow.review.negative_label && (
                  <Button variant="outline" disabled={workflow.busy} onClick={() => workflow.send("cancel", "decision")}>
                    {workflow.speech.language === "hi" ? "बाद में फैसला करें" : "Decide later"}
                  </Button>
                )}
              </div>
            </section>
          )}
          {workflow.speech.message?.error &&
            workflow.draft &&
            !workflow.review && (
              <Button
                variant="outline"
                disabled={workflow.busy}
                onClick={workflow.reloadDraft}
              >
                {workflow.speech.language === "hi"
                  ? "मौजूदा मसौदा खोलें"
                  : "Reload current draft"}
              </Button>
            )}
          {workflow.refreshNotice && (
            <p role="status" lang={workflow.speech.language}>
              {workflow.refreshNotice}
            </p>
          )}
          {tab === "work" && !selected && !showNew && <WorkHistory workflow={workflow} role={user.role} />}
          {workflow.history && (
            <section className="panel" aria-labelledby="agent-history">
              <h2 id="agent-history">{workflow.speech.language === "hi" ? "खाते से मिले बैच" : "Matching batches"}</h2>
              {[...new Set(workflow.history.flatMap((report) => report.batch_ids))].map((id) => (
                <Button type="button" key={id} variant="outline" onClick={() =>
                  void workflow.runBatchAction({ tool: "timeline", batch_ref: id })
                }>{id}</Button>
              ))}
              {!workflow.history.some((report) => report.batch_count) && (
                <p>{workflow.speech.language === "hi" ? "कोई बैच नहीं मिला।" : "No matching batches."}</p>
              )}
            </section>
          )}
          {showNew && worker && (
            <NewBatch workflow={workflow} onClose={() => setShowNew(false)} />
          )}
          {!showNew && workflow.draft && worker && !workflow.review && (
            <DraftReview draft={workflow.draft} workflow={workflow} />
          )}
          {selected ? (
            <section className="panel detail">
              <button
                className="text-button"
                onClick={() => {
                  setSelected(null);
                  void workflow.guideScreen(tab);
                }}
              >
                Back to work
              </button>
              <div className="section-heading">
                <h2>{selected.item}</h2>
                <Status batch={selected} />
              </div>
              <div className="detail-grid">
                {[
                  ["Pieces", selected.quantity],
                  ["Rate / piece", money(selected.rate_paise)],
                  ["Potential value", money(selected.potential_paise)],
                  ...(selected.issued_date ? [["Issue date", selected.issued_date]] : []),
                  ["Due date", selected.due_date],
                  ["Worker", selected.worker],
                  ["Contractor", selected.contractor],
                  ["Visibility", selected.visibility],
                  ["Terms version", selected.terms_version],
                  ["Record version", selected.version],
                ].map(([k, v]) => (
                  <div key={k}>
                    <span className="muted">{k}</span>
                    <strong>{v}</strong>
                  </div>
                ))}
              </div>
              <h3>Material notes</h3>
              <p>{selected.material_notes || "No material notes added."}</p>
              <p className="info-note">
                Potential value becomes earned wages only after accepted work is
                confirmed.
              </p>
              {selected.is_demo && (
                <p className="muted">
                  Fictional historical example. No real worker or payment is
                  represented.
                </p>
              )}
              <div className="action-row">
                <Button variant="outline" disabled={workflow.busy} onClick={() => void workflow.runBatchAction({ tool: "balance", batch_ref: selected.id })}>Returns and wages</Button>
                <Button variant="outline" disabled={workflow.busy} onClick={() => void workflow.runBatchAction({ tool: "evidence_lookup", batch_ref: selected.id })}>Evidence</Button>
                {worker && <Button variant="outline" disabled={workflow.busy} onClick={() => void workflow.runBatchAction({ tool: "evidence_capture", batch_ref: selected.id })}>Capture condition</Button>}
                <Button variant="outline" disabled={workflow.busy} onClick={() => void workflow.runBatchAction({ tool: "discrepancies", batch_ref: selected.id })}>Discrepancies and rates</Button>
              </div>
              {["evidence", "capture", "discrepancies"].includes(panel) ? (
                <EvidencePanel key={selected.id} batch={selected} user={user} workflow={workflow}
                  panel={panel} revision={evidenceRevision} focusPhoto={focusPhoto} />
              ) : (
                <SettlementPanel key={selected.id} batch={selected} user={user} workflow={workflow} panel={panel} onPanel={setPanel} />
              )}
              {!workflow.review && (
                <BatchActions
                  batch={selected}
                  user={user}
                  workflow={workflow}
                  onUpdated={setSelected}
                />
              )}
            </section>
          ) : (
            <>
              {(tab === "work" || tab === "money") && (
                <>
                  <div className="stats-grid">
                    <Stat
                      label="Potential earnings"
                      value={money(t.potential_paise || 0)}
                      note="Value of issued work"
                      icon={BriefcaseBusiness}
                    />
                    <Stat
                      label="Confirmed payable"
                      value={money(t.payable_paise || 0)}
                      note="From confirmed accepted work"
                      icon={Check}
                    />
                    <Stat
                      label="Payments received"
                      value={money(t.received_paise || 0)}
                      note="Confirmed receipts"
                      icon={Wallet}
                    />
                    <Stat
                      label="Confirmed outstanding"
                      value={money(t.balance_paise || 0)}
                      note="Payable less received"
                      icon={Clock3}
                      highlight
                    />
                  </div>
                  {tab === "work" && (
                    <div className="work-banner">
                      <div className="banner-icon">
                        <AudioLines size={28} />
                      </div>
                      <div>
                        <h2>Say it. Review it. Keep a record.</h2>
                        <p>
                          Use Wispr Flow in the command field, or simply type.
                        </p>
                      </div>
                      <span className="pill">
                        {caps && caps.phase >= 2
                          ? "VOICE + TEXT"
                          : "VOICE · PHASE 2"}
                      </span>
                    </div>
                  )}
                </>
              )}
              {(tab === "work" || tab === "records" || tab === "pending") && (
                <section className="panel">
                  <div className="section-heading">
                    <div>
                      <h2>
                        {tab === "pending"
                          ? "Waiting for your review"
                          : tab === "records"
                            ? "Your work records"
                            : "Your batches"}{" "}
                        <span className="count">
                          {data?.batches.filter(
                            (b) =>
                              tab !== "pending" || b.acknowledgement === "pending",
                          ).length || 0}
                        </span>
                      </h2>
                      <p className="muted">
                        {tab === "pending"
                          ? "Review the exact shared terms before responding."
                          : "Every batch has its own terms and its own story."}
                      </p>
                    </div>
                    {worker && (
                      <Button
                        variant="outline"
                        disabled={workflow.busy}
                        onClick={() => {
                          setShowNew(true);
                          setSelected(null);
                          void workflow.guideScreen("new");
                          window.scrollTo({ top: 0, behavior: "smooth" });
                        }}
                      >
                        <Plus size={17} />
                        New batch
                      </Button>
                    )}
                  </div>
                  <div className="batch-list">
                    {data?.batches
                      .filter(
                        (b) =>
                          tab !== "pending" || b.acknowledgement === "pending",
                      )
                      .map((b) => (
                        <button
                          className="batch-row"
                          key={b.id}
                          onClick={() => {
                            setSelected(b);
                            setPanel("settlement");
                            setFocusPhoto("");
                            void workflow.guideScreen("batch");
                          }}
                        >
                          <span className="batch-icon">
                            <Scissors size={24} />
                          </span>
                          <span className="batch-main">
                            <strong>
                              {b.item} <span className="batch-id">{b.id}</span>
                            </strong>
                            <span>
                              {worker ? b.contractor : b.worker} · {b.quantity}{" "}
                              pieces × {money(b.rate_paise)}
                            </span>
                            <small>
                              {b.is_demo ? "Fictional sample · " : ""}Due{" "}
                              {b.due_date}
                            </small>
                          </span>
                          <span className="batch-value">
                            <strong>{money(b.potential_paise)}</strong>
                            <small>potential value</small>
                          </span>
                          <Status batch={b} />
                          <ChevronRight className="row-chevron" size={18} />
                        </button>
                      ))}
                    {!data?.batches.filter(
                      (b) =>
                        tab !== "pending" || b.acknowledgement === "pending",
                    ).length && (
                      <div className="empty-state">
                        <PackageCheck size={34} />
                        <h3>
                          {tab === "pending"
                            ? "All caught up"
                            : "A fresh start"}
                        </h3>
                        <p>
                          No{" "}
                          {tab === "pending"
                            ? "shared records waiting for review"
                            : "batches to display"}
                          .
                        </p>
                      </div>
                    )}
                  </div>
                </section>
              )}
              {tab === "money" && (
                <section className="panel">
                  <h2>Keep each amount clear</h2>
                  <div className="money-breakdown">
                    <div>
                      <span>Pending / rework</span>
                      <strong>{money(t.pending_paise || 0)}</strong>
                    </div>
                    <div>
                      <span>Disputed work</span>
                      <strong>{money(t.disputed_paise || 0)}</strong>
                    </div>
                  </div>
                  <p className="info-note">
                    These amounts are separate from confirmed payable wages.
                  </p>
                  <h3>{worker ? "Open balances and proposals" : "Confirmed dues and pending receipts"}</h3>
                  <div className="batch-list">
                    {data?.batches.filter((b) => b.balance_paise > 0 || b.settlement_pending).map((b) => (
                      <button className="batch-row" key={b.id} onClick={() => {
                        setSelected(b);
                        setPanel("settlement");
                        void workflow.runBatchAction({ tool: "balance", batch_ref: b.id });
                      }}>
                        <span className="batch-main"><strong>{b.id} · {b.item}</strong>
                          {b.settlement_pending && <small>Worker {b.settlement_pending} confirmation pending</small>}
                        </span>
                        <span className="batch-value"><strong>{money(b.balance_paise)}</strong><small>confirmed outstanding</small></span>
                      </button>
                    ))}
                  </div>
                </section>
              )}
              {tab === "workers" && (
                <section className="panel">
                  <h2>Workers with shared records</h2>
                  {data?.workers.map((w) => (
                    <div className="worker-row" key={w.id}>
                      <span className="avatar">{w.name[0]}</span>
                      <strong>{w.name}</strong>
                      <span className="muted">Fictional demo account</span>
                    </div>
                  ))}
                </section>
              )}
              {tab === "help" && (
                <section className="panel">
                  <h2>A workspace that speaks your language</h2>
                  <p>
                    Start a voice conversation and choose Hindi or English.
                    If you enable auto-send, finish speaking in Wispr Flow to send
                    the command. You can also type and press Send.
                  </p>
                  <p>
                    Choose English or Hindi in the voice controls. Turn voice on
                    for guidance and use Read details aloud when you are in a
                    private place. A private record stays private until you
                    explicitly share it. Sharing is a request for
                    acknowledgement, not proof of agreement.
                  </p>
                  <h3>Feature availability</h3>
                  <div className="capability-list">
                    {caps?.features.map((f) => (
                      <div key={f.id}>
                        <span>{f.label}</span>
                        <span
                          className={
                            f.status === "Working" ? "badge green" : "badge"
                          }
                        >
                          {f.status}
                        </span>
                      </div>
                    ))}
                  </div>
                  <p className="muted">
                    Private help notes and formal review · Pending · Phase 6
                  </p>
                </section>
              )}
            </>
          )}
          <footer className="content-footer">
            <ShieldCheck size={15} />
            Worker-controlled records. Shared only by choice.
            <span>Phases {caps && caps.phase > 1 ? `1–${caps.phase}` : "1"} · SwarHaq</span>
          </footer>
        </main>
        <Composer
          workflow={workflow}
          role={user.role}
          aiStatus={workflow.aiStatus || caps?.ai_status || "missing_key"}
          diagnosticsEnabled={caps?.voice_diagnostics === true}
        />
      </div>
    </div>
  );
}
function Brand() {
  return (
    <div className="brand">
      <span>
        <AudioLines size={27} />
      </span>
      <div>
        SwarHaq<small lang="hi">स्वर से हक़ तक</small>
      </div>
    </div>
  );
}
function Stat({
  label,
  value,
  note,
  icon: Icon,
  highlight = false,
}: {
  label: string;
  value: string;
  note: string;
  icon: typeof Wallet;
  highlight?: boolean;
}) {
  return (
    <section className={`stat ${highlight ? "highlight" : ""}`}>
      <div>
        <span>{label}</span>
        <Icon size={19} />
      </div>
      <strong>{value}</strong>
      <small>{note}</small>
    </section>
  );
}
function Status({ batch }: { batch: Batch }) {
  return (
    <span
      className={`badge ${batch.visibility === "private" ? "private" : batch.acknowledgement === "acknowledged" ? "green" : batch.acknowledgement === "declined" ? "declined" : ""}`}
    >
      {batch.visibility === "private" ? (
        <LockKeyhole size={13} />
      ) : batch.acknowledgement === "acknowledged" ? (
        <Check size={14} />
      ) : (
        <Clock3 size={13} />
      )}{" "}
      {batch.visibility === "private"
        ? "Only you"
        : batch.acknowledgement === "acknowledged"
          ? "Acknowledged"
          : batch.acknowledgement === "declined"
            ? "Declined"
            : "Awaiting review"}
    </span>
  );
}
