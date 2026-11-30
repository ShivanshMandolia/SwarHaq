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
  House,
  ClipboardCheck,
  ArrowUpRight,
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
import { WorkspaceInbox } from "@/components/dashboard-home";
import { VoiceOrb } from "@/components/voice-orb";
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
  const [tab, setTab] = useState("home"),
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
      setTab((current) => current === "home" ? "work" : current);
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
      else setTab("home");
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
  function openBatch(batch: Batch, nextPanel = "settlement") {
    setSelected(batch);
    setPanel(nextPanel);
    setFocusPhoto("");
    setShowNew(false);
    void workflow.guideScreen("batch");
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
    setTab("home");
    setShowNew(false);
    setError("");
  }
  const worker = user?.role === "worker";
  const nav = worker
    ? [
        { id: "home", label: "Home", hi: "मुख्य पेज", icon: House },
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
        { id: "home", label: "Home", hi: "मुख्य पेज", icon: House },
        { id: "workers", label: "Workers", hi: "कारीगर", icon: Users },
        {
          id: "work",
          label: "Issued Work",
          hi: "दिया हुआ काम",
          icon: BriefcaseBusiness,
        },
        { id: "returns", label: "Returns", hi: "वापसी", icon: ClipboardCheck },
        { id: "money", label: "Payments", hi: "हिसाब", icon: Wallet },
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
            <h1>
              Work smarter.
              <br />
              <em>Speak freely.</em>
            </h1>
            <p>
              Use your voice to record work, track wages and review shared terms.
            </p>
            <div className="story-promise">
              <ShieldCheck />
              Your records stay in your hands.
            </div>
          </div>
          <VoiceOrb />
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
                  type="button"
                  aria-pressed={email.startsWith(role)}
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
  const hi = workflow.speech.language === "hi";
  const tr = (en: string, hindi: string) => hi ? hindi : en;
  const currentSection = nav.find((item) => item.id === tab);
  const onHome = tab === "home" && !selected && !showNew;
  const active = (data?.batches ?? []).filter((b) => !b.return_confirmed && b.acknowledgement !== "declined");
  const wageLabel = worker ? tr("Outstanding wages", "बकाया मज़दूरी") : tr("Wages owed", "देने वाली मज़दूरी");
  const paymentLabel = worker ? tr("Payments received", "मिला हुआ भुगतान") : tr("Confirmed payments", "पुष्टि हुए भुगतान");
  const value = (paise: number | undefined) => data ? money(paise ?? 0) : "—";
  function openMoney() {
    showSection("money");
    void workflow.guideScreen("money");
  }
  const listedBatches = (data?.batches ?? []).filter((b) => {
    if (tab === "pending") return b.acknowledgement === "pending";
    if (tab === "returns") return b.return_confirmed || b.settlement_pending === "return" || (b.acknowledgement === "acknowledged" && !b.is_demo);
    return true;
  }).slice(0, tab === "home" ? 5 : undefined);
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
                {hi ? n.hi : n.label}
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
      <div className={onHome ? "workspace workspace-home" : "workspace"}>
        <header className="topbar">
          <span className="mobile-brand">
            SwarHaq <AudioLines size={20} />
          </span>
          <span className="breadcrumb">
            {tr("Workspace", "कार्यक्षेत्र")} <span>/</span> {hi ? currentSection?.hi : currentSection?.label}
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
          <div className={onHome ? "page-heading home-heading" : "page-heading"}>
            <div>
              {onHome && <p className="home-greeting">{tr("Welcome", "नमस्ते")}, {user.name}</p>}
              <h1>
                {selected
                  ? `Batch ${selected.id}`
                  : onHome
                    ? tr("Work smarter. Speak freely.", "काम का हिसाब रखें। खुलकर बोलें।")
                    : (hi ? currentSection?.hi : currentSection?.label)
                      || (tab === "pending" ? tr("Acknowledgements", "पुष्टि") : tr("Help", "मदद"))}
              </h1>
            </div>
            <Button
              variant="outline"
              onClick={() => {
                workflow.speech.allowNext();
                void refresh().catch(workflow.reportError);
              }}
            >
              <RefreshCw size={16} />
              {tr("Refresh", "रीफ़्रेश")}
            </Button>
          </div>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <div className={onHome ? "home-top" : undefined}>
            <Composer
              workflow={workflow}
              role={user.role}
              aiStatus={workflow.aiStatus || caps?.ai_status || "missing_key"}
              diagnosticsEnabled={caps?.voice_diagnostics === true}
              featured={onHome}
            />
            {onHome && <div className="home-stats">
              <Stat label={wageLabel} value={value(t.balance_paise)} icon={Wallet} highlight
                note={tr("Confirmed and unpaid", "पक्की, अभी बाकी")} onOpen={openMoney} />
              <Stat label={paymentLabel} value={value(t.received_paise)} icon={Check}
                note={tr("Confirmed receipts", "पुष्टि हुई रसीदें")} onOpen={openMoney} />
              <div className="home-stat-pair">
                <Stat label={tr("Confirmed payable", "पक्की मज़दूरी")} value={value(t.payable_paise)} icon={Wallet} />
                <Stat label={tr("Active work", "चल रहा काम")} value={data ? String(active.length) : "—"} icon={BriefcaseBusiness} />
              </div>
            </div>}
          </div>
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
              className="panel frosted-review"
              lang={workflow.speech.language}
              aria-labelledby="saved-batch-review"
            >
              <h2 id="saved-batch-review">
                {workflow.review.photos ? (workflow.speech.language === "hi" ? "साझा करने से पहले फ़ोटो जाँचें" : "Review photos to share") :
                 workflow.review.return_fields ? (workflow.speech.language === "hi" ? "वापसी प्रस्ताव की समीक्षा" : "Review return proposal") :
                 workflow.review.settlement_kind === "payment" ? tr("Review payment", "भुगतान जाँचें") :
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
                   workflow.review.payment_fields ? tr("Send payment declaration", "भुगतान की जानकारी भेजें") :
                   workflow.review.settlement_kind === "payment" ? tr("Yes, I received it", "हाँ, भुगतान मिला") :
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
                {tr("Back to list", "सूची पर वापस")}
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
              {tab === "money" && (
                <>
                  <div className="stats-grid">
                    <Stat
                      label={wageLabel}
                      value={value(t.balance_paise)}
                      icon={Clock3}
                      highlight
                    />
                    <Stat
                      label={paymentLabel}
                      value={value(t.received_paise)}
                      icon={Wallet}
                    />
                    <Stat
                      label={tr("Confirmed payable", "पक्की मज़दूरी")}
                      value={value(t.payable_paise)}
                      icon={Check}
                    />
                    <Stat
                      label={tr("Potential value", "संभावित रकम")}
                      value={value(t.potential_paise)}
                      icon={BriefcaseBusiness}
                    />
                  </div>
                </>
              )}
              {tab === "home" && <WorkspaceInbox data={data} worker={worker} hi={hi}
                hasDraft={Boolean(workflow.draft && !["committed", "cancelled"].includes(workflow.draft.status))}
                onDraft={() => {
                  void workflow.send("continue draft");
                  requestAnimationFrame(() => document.getElementById("draft-review")?.scrollIntoView({ block: "start" }));
                }} onOpen={openBatch} />}
              {["home", "work", "records", "pending", "returns"].includes(tab) && (
                <section className="panel">
                  <div className="section-heading">
                    <div>
                      <h2>
                        {tab === "home" ? tr("Recent work", "हाल का काम")
                          : tab === "returns" ? tr("Return inspections", "वापसी की जाँच")
                          : tab === "pending"
                          ? tr("Waiting for your review", "आपकी पुष्टि बाकी")
                          : tab === "records"
                            ? tr("Your work records", "काम के रिकॉर्ड")
                            : tr("Work batches", "काम के बैच")}{" "}
                        <span className="count">{listedBatches.length}</span>
                      </h2>
                    </div>
                    {!worker && tab === "work" && <Button variant="outline" onClick={() => {
                      showSection("pending");
                      void workflow.guideScreen("pending");
                    }}>{tr("Acknowledgements", "पुष्टि")} · {data?.pending_count ?? 0}</Button>}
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
                        {tr("New batch", "नया बैच")}
                      </Button>
                    )}
                  </div>
                  <div className="batch-list">
                    {listedBatches
                      .map((b) => (
                        <button
                          className="batch-row"
                          key={b.id}
                          onClick={() => openBatch(b)}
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
                          {tab === "returns" ? <span className={`badge ${b.return_confirmed ? "green" : ""}`}>
                            {b.return_confirmed ? tr("Confirmed", "पुष्टि हुई") : b.settlement_pending === "return" ? tr("Awaiting worker", "कामगार की पुष्टि बाकी") : tr("Ready for inspection", "जाँच के लिए तैयार")}
                          </span> : <Status batch={b} />}
                          <ChevronRight className="row-chevron" size={18} />
                        </button>
                      ))}
                    {!listedBatches.length && (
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
                      <span>Conditional rework</span>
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
                    {data?.batches.filter((b) => b.balance_paise > 0 || b.received_paise > 0 || b.settlement_pending === "payment").map((b) => (
                      <button className="batch-row" key={b.id} onClick={() => {
                        setSelected(b);
                        setPanel("settlement");
                        void workflow.runBatchAction({ tool: "balance", batch_ref: b.id });
                      }}>
                        <span className="batch-main"><strong>{b.id} · {b.item}</strong>
                          {b.settlement_pending === "payment" && <small>{worker ? "Confirm payment received" : "Awaiting worker receipt confirmation"}</small>}
                          {b.received_paise > 0 && <small>{money(b.received_paise)} · {worker ? "confirmed received" : "confirmed paid"}</small>}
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
                      <span className="muted">{data.batches.filter((batch) => batch.worker_id === w.id).length} {tr("shared batches", "साझा बैच")}</span>
                    </div>
                  ))}
                </section>
              )}
              {tab === "help" && (
                <section className="panel">
                  <h2>{tr("Help & Review", "मदद और समीक्षा")}</h2>
                  {worker && <div className="task-list">
                    <h3>{tr("Evidence, rates and private reviews", "साक्ष्य, दर और निजी समीक्षा")}</h3>
                    {data?.batches.map((batch) => <button type="button" className="task-row" key={batch.id}
                      onClick={() => void workflow.runBatchAction({ tool: "discrepancies", batch_ref: batch.id })}>
                      <FolderHeart size={20} /><span><strong>{batch.id} · {batch.item}</strong><small>{batch.contractor}</small></span><ChevronRight size={17} />
                    </button>)}
                    {!data?.batches.length && <p className="muted">{tr("Save a work record to review it here.", "यहाँ समीक्षा के लिए काम का रिकॉर्ड सहेजें।")}</p>}
                  </div>}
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
                    Formal dispute resolution · Pending · Phase 6
                  </p>
                </section>
              )}
            </>
          )}
          <footer className="content-footer">
            <ShieldCheck size={15} />
            Worker-controlled records. Shared only by choice.
            {!worker && <button type="button" className="text-button" onClick={() => {
              showSection("help");
              void workflow.guideScreen("help");
            }}>{tr("Help", "मदद")}</button>}
          </footer>
        </main>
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
  icon: Icon,
  highlight = false,
  note,
  onOpen,
}: {
  label: string;
  value: string;
  icon: typeof Wallet;
  highlight?: boolean;
  note?: string;
  onOpen?: () => void;
}) {
  const className = `stat ${highlight ? "highlight" : ""}`;
  const content = (
    <>
      <div>
        <span className="stat-label"><Icon size={15} aria-hidden="true" />{label}</span>
        {onOpen && <ArrowUpRight size={19} className="stat-arrow" aria-hidden="true" />}
      </div>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </>
  );
  return onOpen
    ? <button type="button" className={`${className} stat-link`} onClick={onOpen}>{content}</button>
    : <section className={className}>{content}</section>;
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
