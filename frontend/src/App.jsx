import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  BookOpen,
  DoorOpen,
  Hammer,
  Home,
  Library,
  Map,
  MessageCircle,
  Route,
  ShieldCheck,
  Sparkles,
  Trophy,
} from "lucide-react";
import {
  API_OFFLINE_MESSAGE,
  askQuickAnswer,
  buildLesson,
  getApiHealth,
  getHomeState,
  hasConfiguredApiKey,
  reviewHomework,
  sendFeedback,
} from "./api.js";

const realms = [
  {
    id: "quick",
    realm: "Alfheim",
    title: "Quick Answer",
    short: "Ready",
    detail: "Ask a direct question and get a clean answer.",
    page: "chat",
    icon: MessageCircle,
  },
  {
    id: "study",
    realm: "Midgard",
    title: "Study Path",
    short: "Core path",
    detail: "Build lessons, practice tasks, and next steps.",
    page: "study",
    icon: BookOpen,
  },
  {
    id: "weak",
    realm: "Niflheim",
    title: "Weak Spots",
    short: "Needs profile",
    detail: "Repair gaps, forgotten ideas, and prerequisite issues.",
    page: "home",
    icon: ShieldCheck,
  },
  {
    id: "achievements",
    realm: "Asgard",
    title: "Achievements",
    short: "Tracking",
    detail: "Track earned progress, streaks, repaired concepts, and unlocked doors.",
    page: "achievements",
    icon: Trophy,
  },
  {
    id: "homework",
    realm: "Svartalfheim",
    title: "Homework Forge",
    short: "Ready",
    detail: "Paste homework, code, notes, or explanations for review.",
    page: "study",
    icon: Hammer,
  },
  {
    id: "challenge",
    realm: "Jotunheim",
    title: "Challenge Path",
    short: "Staged",
    detail: "Harder tasks and deeper questions when the learner is ready.",
    page: "study",
    icon: Route,
  },
];

const realmPositions = {
  quick: { left: "24%", top: "46%" },
  study: { left: "50%", top: "29%" },
  weak: { left: "25%", top: "64%" },
  achievements: { left: "70%", top: "38%" },
  homework: { left: "76%", top: "53%" },
  challenge: { left: "69%", top: "68%" },
};

const branchPaths = {
  quick: "M 600 590 C 520 510, 410 430, 285 350",
  study: "M 600 590 C 610 455, 612 320, 600 220",
  weak: "M 600 610 C 485 585, 390 530, 300 488",
  achievements: "M 600 586 C 680 470, 760 365, 842 290",
  homework: "M 600 600 C 710 535, 825 475, 910 405",
  challenge: "M 600 620 C 720 625, 790 595, 828 516",
};

const navItems = [
  { id: "home", label: "Home", icon: Home },
  { id: "chat", label: "Chat", icon: MessageCircle },
  { id: "profile", label: "Profile", icon: ShieldCheck },
  { id: "study", label: "Study", icon: BookOpen },
  { id: "achievements", label: "Achievements", icon: Trophy },
  { id: "rules", label: "Rules", icon: Map },
];

const fadeUp = {
  hidden: { opacity: 0, y: 24 },
  visible: { opacity: 1, y: 0 },
};

const pageVariants = {
  hidden: { opacity: 0, y: 18 },
  visible: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -14 },
};

const sectionViewport = { once: true, amount: 0.2 };

const defaultApiStatus = {
  state: "checking",
  label: "Checking",
  message: "Checking Python API status...",
  devNote: "",
};

function statusFromHealth(payload) {
  const security = payload?.security || {};
  const apiKeyRequired = Boolean(security.api_key_required);

  if (apiKeyRequired && !hasConfiguredApiKey()) {
    return {
      state: "security-required",
      label: "Security required",
      message: "API key required. Set VITE_OPENDOOR_API_KEY to match OPENDOOR_API_KEY.",
      devNote: "",
    };
  }

  return {
    state: "connected",
    label: "Connected",
    message: apiKeyRequired
      ? "Python API connected with API-key protection."
      : "Python API connected.",
    devNote: apiKeyRequired ? "" : "Local dev security relaxed",
  };
}

function statusFromError(error) {
  if (error?.status === 401 || error?.status === 403) {
    return {
      state: "security-required",
      label: "Security required",
      message: error.userMessage || "API key required.",
      devNote: "",
    };
  }

  if (error?.status === "offline") {
    return {
      state: "offline",
      label: "Offline",
      message: API_OFFLINE_MESSAGE,
      devNote: "",
    };
  }

  return {
    state: "error",
    label: "Error",
    message: error?.userMessage || "Python API status could not be checked.",
    devNote: "",
  };
}

function resultFromError(error, actionLabel) {
  const title = error?.title || `${actionLabel} failed`;
  const answer =
    error?.userMessage ||
    "OpenDoor could not complete that request. The normal beta view hides internal error details.";

  return {
    status: "api_error",
    title,
    failed_action: actionLabel,
    answer,
    next_actions: [error?.tryNext || "Check the Python API, then try again."],
  };
}

function PageFrame({ pageId, children }) {
  return (
    <motion.div
      animate="visible"
      className="page-motion"
      exit="exit"
      initial="hidden"
      key={pageId}
      transition={{ duration: 0.28, ease: "easeOut" }}
      variants={pageVariants}
    >
      {children}
    </motion.div>
  );
}

function Sidebar({
  currentPage,
  goToPage,
  currentRealm,
  userEmail,
  setUserEmail,
  profileStatus,
  startNewSession,
  apiStatus,
}) {
  return (
    <aside className="sidebar">
      <div className="brand-block">
        <div className="brand-mark">
          <DoorOpen size={22} />
        </div>
        <div>
          <div className="brand-name">OpenDoor</div>
          <div className="brand-sub">Open the door. Find your house.</div>
        </div>
      </div>

      <label className="side-section">
        <span className="tiny-label">Current user</span>
        <input
          className="side-input"
          value={userEmail}
          onChange={(event) => setUserEmail(event.target.value)}
        />
      </label>

      <div className={`api-status-card ${apiStatus.state}`}>
        <span className="tiny-label">Python API</span>
        <strong>{apiStatus.label}</strong>
        <span>{apiStatus.message}</span>
        {apiStatus.devNote && <em>{apiStatus.devNote}</em>}
      </div>

      <div className="status-card is-current">
        <span className="tiny-label">Current realm</span>
        <strong>
          {currentRealm.realm} / {currentRealm.title}
        </strong>
        <span>{currentRealm.detail}</span>
        <em>Active</em>
      </div>

      <div className="status-card muted">
        <span className="tiny-label">Profile</span>
        <strong>{profileStatus || "No profile yet"}</strong>
        <span>Owner/admin scoped. Runtime data stays local.</span>
      </div>

      <nav className="nav-list" aria-label="OpenDoor navigation">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <button
              className={`nav-item ${currentPage === item.id ? "active" : ""}`}
              key={item.id}
              onClick={() => goToPage(item.id)}
              type="button"
            >
              <Icon size={17} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <button className="ghost-button" onClick={startNewSession} type="button">
        Start New Session
      </button>

      <p className="side-note">Admin and debug doors stay gated in Python.</p>
    </aside>
  );
}

function FriendBetaBanner() {
  return (
    <motion.aside
      className="beta-banner"
      initial="hidden"
      transition={{ duration: 0.3, ease: "easeOut" }}
      variants={fadeUp}
      viewport={sectionViewport}
      whileInView="visible"
    >
      <strong>Friends beta</strong>
      <span>This is an early learning prototype. Please try to break it and report confusing flows.</span>
    </motion.aside>
  );
}

function PageIntro() {
  return (
    <motion.section
      animate="visible"
      className="page-intro"
      initial="hidden"
      transition={{ duration: 0.35, ease: "easeOut" }}
      variants={fadeUp}
    >
      <span className="eyebrow">OpenDoor</span>
      <h1>Open the door. Find your house.</h1>
      <p>A learner-modeling platform with an AI tutor sitting on top.</p>
    </motion.section>
  );
}

function YggdrasilHero({ selectedRealmId, selectRealm }) {
  return (
    <motion.section
      animate="visible"
      aria-label="Yggdrasil learning world"
      className="yggdrasil-hero"
      initial="hidden"
      transition={{ duration: 0.42, ease: "easeOut" }}
      variants={fadeUp}
    >
      <div className="space-layer" />
      <div className="cosmic-ring" />
      <div className="particle-orb" />

      <svg className="world-tree-svg" viewBox="0 0 1200 760" aria-hidden="true">
        <defs>
          <linearGradient id="livingTrunk" x1="0%" x2="100%" y1="0%" y2="100%">
            <stop offset="0%" stopColor="#f5d8c4" />
            <stop offset="45%" stopColor="#b083c4" />
            <stop offset="100%" stopColor="#4b3175" />
          </linearGradient>
          <linearGradient id="rootGlow" x1="0%" x2="100%" y1="0%" y2="0%">
            <stop offset="0%" stopColor="#5b4b6f" />
            <stop offset="50%" stopColor="#dfc3c0" />
            <stop offset="100%" stopColor="#7d58ff" />
          </linearGradient>
        </defs>

        <path className="root-path" d="M 600 655 C 480 682, 334 692, 160 722" />
        <path className="root-path" d="M 600 655 C 720 690, 880 690, 1060 724" />
        <path className="root-path" d="M 600 650 C 520 718, 400 738, 274 746" />
        <path className="root-path" d="M 600 650 C 690 714, 810 738, 948 746" />
        <path className={`root-path ${selectedRealmId ? "active" : ""}`} d="M 600 640 C 560 704, 604 732, 600 758" />

        <path
          className="tree-trunk"
          d="M 610 660 C 590 575, 604 515, 620 456 C 642 374, 602 306, 590 218"
        />
        <path
          className="tree-trunk"
          d="M 572 664 C 610 560, 570 510, 548 442 C 522 358, 554 298, 590 218"
        />
        <path
          className="tree-trunk-glow"
          d="M 596 654 C 604 560, 596 472, 604 388 C 612 310, 596 256, 590 218"
        />

        <path className="branch-path" d="M 596 310 C 500 245, 392 220, 270 248" />
        <path className="branch-path" d="M 590 262 C 702 190, 808 198, 936 245" />
        <path className="branch-path" d="M 606 390 C 482 330, 352 330, 215 378" />
        <path className="branch-path" d="M 610 402 C 742 340, 852 345, 1012 375" />
        <path className="branch-path" d="M 600 492 C 494 455, 380 464, 260 526" />
        <path className="branch-path" d="M 608 505 C 730 470, 844 488, 990 548" />

        {realms.map((realm) => (
          <path
            className={`branch-path ${selectedRealmId === realm.id ? "active" : ""}`}
            d={branchPaths[realm.id]}
            key={realm.id}
          />
        ))}
      </svg>

      <div className="hero-copy">
        <span className="eyebrow">YGGDRASIL</span>
        <h1>
          Choose the door,
          <br />
          then begin your journey.
        </h1>
        <p>The map is the learning world. The input underneath stays the main action.</p>
      </div>

      {realms.map((realm) => {
        const Icon = realm.icon;
        return (
          <motion.button
            className={`realm-node ${selectedRealmId === realm.id ? "active" : ""}`}
            key={realm.id}
            onClick={() => selectRealm(realm.id, false)}
            style={realmPositions[realm.id]}
            transition={{ type: "spring", stiffness: 280, damping: 22 }}
            type="button"
            whileHover={{ y: -6, scale: 1.03 }}
            whileTap={{ scale: 0.97 }}
          >
            <span className="node-icon">
              <Icon size={17} />
            </span>
            <span>
              <small>{realm.realm}</small>
              <strong>{realm.title}</strong>
              <em>{realm.short}</em>
            </span>
          </motion.button>
        );
      })}
    </motion.section>
  );
}

function SelectedDoorPanel({ selectedRealm, selectRealm }) {
  const Icon = selectedRealm.icon;

  return (
    <AnimatePresence mode="wait">
      <motion.section
        animate="visible"
        className="selected-door-panel"
        exit={{ opacity: 0, y: -12 }}
        initial="hidden"
        key={selectedRealm.id}
        transition={{ duration: 0.24, ease: "easeOut" }}
        variants={fadeUp}
      >
      <div className="panel-icon">
        <Icon size={20} />
      </div>
      <div className="selected-door-main">
        <span className="eyebrow">Selected door</span>
        <h2>
          {selectedRealm.realm} / {selectedRealm.title}
        </h2>
        <p>{selectedRealm.detail}</p>
        <div className="chips">
          <span>{selectedRealm.short}</span>
          <span>Adaptive</span>
          <span>Recommended</span>
        </div>
      </div>
      <div className="selected-door-detail">
        <div>
          <strong>What it does</strong>
          <p>{selectedRealm.detail}</p>
        </div>
        <div>
          <strong>Next step</strong>
          <p>Open the door or type into Start Here.</p>
        </div>
      </div>
      <button
        className="secondary-button"
        onClick={() => selectRealm(selectedRealm.id, true)}
        type="button"
      >
        Open Door
      </button>
      </motion.section>
    </AnimatePresence>
  );
}

function StartHere({ userEmail, selectedMode, setSelectedMode }) {
  const [message, setMessage] = useState("");
  const [goal, setGoal] = useState("");
  const [level, setLevel] = useState("Beginner");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  function handleMessageKeyDown(event) {
    if (event.key === "Enter" && (!event.shiftKey || event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      runOpenDoor();
    }
  }

  async function runOpenDoor() {
    if (loading) return;

    const cleanMessage = message.trim();

    if (!cleanMessage) {
      setResult({
        status: "empty",
        title: "No input",
        answer: "Type what you want to learn, ask, or review.",
      });
      return;
    }

    setLoading(true);
    setResult(null);

    try {
      if (selectedMode === "lesson") {
        setResult(await buildLesson(cleanMessage, level, goal, userEmail));
      } else if (selectedMode === "homework") {
        setResult(await reviewHomework(goal || cleanMessage, cleanMessage, userEmail));
      } else {
        setResult(await askQuickAnswer(cleanMessage, userEmail));
      }
    } catch (error) {
      const actionLabel =
        selectedMode === "lesson"
          ? "Build Lesson"
          : selectedMode === "homework"
            ? "Review Homework"
            : "Quick Answer";
      setResult(resultFromError(error, actionLabel));
    } finally {
      setLoading(false);
    }
  }

  return (
    <motion.section
      className="start-panel"
      initial="hidden"
      transition={{ duration: 0.34, ease: "easeOut" }}
      variants={fadeUp}
      viewport={sectionViewport}
      whileInView="visible"
    >
      <div className="panel-heading">
        <span className="eyebrow">Start here</span>
        <h2>What do you want to learn, ask, or review?</h2>
        <p>The tree chooses context; this box starts the work.</p>
      </div>

      <textarea
        aria-busy={loading}
        value={message}
        onChange={(event) => setMessage(event.target.value)}
        onKeyDown={handleMessageKeyDown}
        placeholder="Example: what is 2+2, build a beginner lesson on circuits, or review my homework answer"
      />

      {loading && <div className="loading-line">Running OpenDoor. Keep this tab open.</div>}

      <div className="mode-row">
        <button
          className={selectedMode === "quick" ? "active" : ""}
          disabled={loading}
          onClick={() => setSelectedMode("quick")}
          type="button"
        >
          Quick Answer
        </button>
        <button
          className={selectedMode === "lesson" ? "active" : ""}
          disabled={loading}
          onClick={() => setSelectedMode("lesson")}
          type="button"
        >
          Build Lesson
        </button>
        <button
          className={selectedMode === "homework" ? "active" : ""}
          disabled={loading}
          onClick={() => setSelectedMode("homework")}
          type="button"
        >
          Review Homework
        </button>
      </div>

      {selectedMode !== "quick" && (
        <div className="lesson-options">
          <select value={level} onChange={(event) => setLevel(event.target.value)}>
            <option>Beginner</option>
            <option>Intermediate</option>
            <option>Advanced</option>
          </select>
          <input
            value={goal}
            onChange={(event) => setGoal(event.target.value)}
            placeholder="Goal or homework topic"
          />
        </div>
      )}

      <div className="action-row">
        <button className="primary-button" disabled={loading} onClick={runOpenDoor} type="button">
          {loading ? "Running..." : "Run OpenDoor"}
          <Sparkles size={16} />
        </button>
        <button className="secondary-button" disabled={loading} onClick={() => setMessage("")} type="button">
          Clear
        </button>
      </div>

      {result && <ResultPanel result={result} />}
    </motion.section>
  );
}

function ScrollSectionPreviews() {
  const previews = [
    {
      title: "Continue learning",
      text: "Pick up the current path without losing the thread.",
      icon: BookOpen,
    },
    {
      title: "Weak Spots",
      text: "Repair gaps, forgotten ideas, and prerequisite issues.",
      icon: ShieldCheck,
    },
    {
      title: "Source Library",
      text: "Keep trusted sources close to lessons and quick answers.",
      icon: Library,
    },
    {
      title: "Achievements",
      text: "Track repaired concepts, streaks, and unlocked doors.",
      icon: Trophy,
    },
    {
      title: "Build Rules",
      text: "Keep the project honest: problem first, no fake confidence, tests before trust.",
      icon: Map,
    },
  ];

  return (
    <motion.section
      aria-label="OpenDoor previews"
      className="scroll-preview-grid"
      initial="hidden"
      variants={{
        hidden: {},
        visible: { transition: { staggerChildren: 0.08 } },
      }}
      viewport={sectionViewport}
      whileInView="visible"
    >
      {previews.map((preview) => {
        const Icon = preview.icon;
        return (
          <motion.article
            className="preview-card"
            key={preview.title}
            transition={{ duration: 0.22, ease: "easeOut" }}
            variants={fadeUp}
            whileHover={{ y: -6 }}
          >
            <span className="preview-icon">
              <Icon size={20} />
            </span>
            <h3>{preview.title}</h3>
            <p>{preview.text}</p>
          </motion.article>
        );
      })}
    </motion.section>
  );
}

function ResultPanel({ result }) {
  const assignment = result.assignment;

  return (
    <section className="result-panel">
      <span className="result-status">{result.status}</span>
      <h3>{result.title || assignment?.topic || "OpenDoor result"}</h3>
      {result.answer && <pre>{result.answer}</pre>}
      {result.message && <p>{result.message}</p>}
      {result.formatted && <pre>{result.formatted}</pre>}

      {assignment && (
        <div className="lesson-result">
          <p>{assignment.summary_card}</p>
          <h4>Why this matters</h4>
          <p>{assignment.why_this_matters}</p>
          <h4>Learning questions</h4>
          <div className="result-list">
            {(assignment.learning_questions?.comprehension || []).map((item) => (
              <span key={item}>{item}</span>
            ))}
          </div>
        </div>
      )}

      {result.next_actions && (
        <div className="chips">
          {result.next_actions.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </div>
      )}

      {result.source_note && <p className="source-note">{result.source_note}</p>}
      {result.failed_action && <p className="error-note">What failed: {result.failed_action}</p>}
    </section>
  );
}

function HomePage({
  selectedRealm,
  selectedRealmId,
  selectRealm,
  selectedMode,
  setSelectedMode,
  userEmail,
}) {
  return (
    <>
      <PageIntro />
      <FriendBetaBanner />
      <YggdrasilHero selectedRealmId={selectedRealmId} selectRealm={selectRealm} />
      <SelectedDoorPanel selectedRealm={selectedRealm} selectRealm={selectRealm} />
      <StartHere
        userEmail={userEmail}
        selectedMode={selectedMode}
        setSelectedMode={setSelectedMode}
      />
      <ScrollSectionPreviews />
    </>
  );
}

function PlaceholderPage({ title, children }) {
  return (
    <section className="placeholder-page">
      <span className="eyebrow">OpenDoor</span>
      <h1>{title}</h1>
      <div>{children}</div>
    </section>
  );
}

export default function App() {
  const [currentPage, setCurrentPage] = useState("home");
  const [selectedRealmId, setSelectedRealmId] = useState("study");
  const [selectedMode, setSelectedMode] = useState("quick");
  const [userEmail, setUserEmail] = useState("local_beta_user@example.local");
  const [homeState, setHomeState] = useState(null);
  const [apiStatus, setApiStatus] = useState(defaultApiStatus);

  const selectedRealm =
    realms.find((realm) => realm.id === selectedRealmId) || realms[1];

  useEffect(() => {
    let isMounted = true;

    getApiHealth()
      .then((payload) => {
        if (isMounted) setApiStatus(statusFromHealth(payload));
      })
      .catch((error) => {
        if (isMounted) setApiStatus(statusFromError(error));
      });

    return () => {
      isMounted = false;
    };
  }, []);

  useEffect(() => {
    getHomeState(userEmail)
      .then(setHomeState)
      .catch(() => {
        setHomeState({
          profile_status: "API offline",
          current_realm: "Midgard",
        });
      });
  }, [userEmail]);

  function selectRealm(realmId, openPage = false) {
    const nextRealm = realms.find((realm) => realm.id === realmId);
    if (!nextRealm) return;

    setSelectedRealmId(realmId);

    if (openPage) {
      setCurrentPage(nextRealm.page || "home");
    }
  }

  function goToPage(pageId) {
    setCurrentPage(pageId);
  }

  function startNewSession() {
    sendFeedback("new_session_started", "React shell requested a new session.", null, userEmail).catch(() => {});
  }

  return (
    <main className="app-shell">
      <Sidebar
        currentPage={currentPage}
        goToPage={goToPage}
        currentRealm={selectedRealm}
        userEmail={userEmail}
        setUserEmail={setUserEmail}
        profileStatus={homeState?.profile_status}
        startNewSession={startNewSession}
        apiStatus={apiStatus}
      />

      <section className="content-shell">
        <AnimatePresence mode="wait">
          {currentPage === "home" && (
            <PageFrame pageId="home">
              <HomePage
                selectedRealm={selectedRealm}
                selectedRealmId={selectedRealmId}
                selectRealm={selectRealm}
                selectedMode={selectedMode}
                setSelectedMode={setSelectedMode}
                userEmail={userEmail}
              />
            </PageFrame>
          )}

          {currentPage === "chat" && (
            <PageFrame pageId="chat">
              <PlaceholderPage title="Chat">
                <StartHere userEmail={userEmail} selectedMode={selectedMode} setSelectedMode={setSelectedMode} />
              </PlaceholderPage>
            </PageFrame>
          )}

          {currentPage === "profile" && (
            <PageFrame pageId="profile">
              <PlaceholderPage title="Profile">
                <p>
                  Profile editor moves here next. Normal users will only see their own profile.
                  Admin views stay gated through the Python access helpers.
                </p>
              </PlaceholderPage>
            </PageFrame>
          )}

          {currentPage === "study" && (
            <PageFrame pageId="study">
              <PlaceholderPage title="Study Path">
                <StartHere userEmail={userEmail} selectedMode={selectedMode} setSelectedMode={setSelectedMode} />
              </PlaceholderPage>
            </PageFrame>
          )}

          {currentPage === "achievements" && (
            <PageFrame pageId="achievements">
              <PlaceholderPage title="Achievements">
                <div className="achievement-grid">
                  <div className="achievement-card">
                    <Trophy size={20} />
                    <strong>First Door Opened</strong>
                    <span>Build your first OpenDoor lesson.</span>
                  </div>
                  <div className="achievement-card">
                    <Sparkles size={20} />
                    <strong>Spark</strong>
                    <span>Ask your first quick question.</span>
                  </div>
                  <div className="achievement-card">
                    <Route size={20} />
                    <strong>Fresh Torch</strong>
                    <span>Start a new lightweight session.</span>
                  </div>
                </div>
              </PlaceholderPage>
            </PageFrame>
          )}

          {currentPage === "rules" && (
            <PageFrame pageId="rules">
              <PlaceholderPage title="Build Rules">
                <div className="rules-list">
                  <p>Problem first, technology second.</p>
                  <p>No fake confidence.</p>
                  <p>No generic AI copy.</p>
                  <p>No generic AI UI.</p>
                  <p>Every feature needs a test.</p>
                  <p>Runtime data stays out of Git.</p>
                </div>
              </PlaceholderPage>
            </PageFrame>
          )}
        </AnimatePresence>
      </section>
    </main>
  );
}
