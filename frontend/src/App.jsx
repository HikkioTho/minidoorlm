import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import ActionSpiral from "./ActionSpiral";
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
  Flower2,
  Lock,
  PencilLine,
  Sparkles,
  TreeDeciduous,
  Trophy,
} from "lucide-react";
import {
  API_OFFLINE_MESSAGE,
  askQuickAnswer,
  buildLesson,
  closeSession,
  getApiHealth,
  getGrowthState,
  getHomeState,
  hasConfiguredApiKey,
  MOCK_MODE,
  acceptNewTerms,
  claimLearner,
  deleteMyData,
  exportMyData,
  getAchievements,
  getLegalVersions,
  getPrivacySettings,
  forgetLearnerKey,
  hasLearnerKey,
  rememberedLearnerEmail,
  legalUrl,
  reviewHomework,
  sendFeedback,
  updatePrivacySettings,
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

// Realm status comes from /api/growth/state's `realms`, which the backend
// computes from real evidence per realm (homework mastery, reviews due,
// weak spots, concepts in flower). A realm with no evidence keeps its
// static label instead of showing a made-up number.
function realmStatusLabel(realm, growthState) {
  return growthState?.realms?.[realm.id]?.label || realm.short;
}

const SNAPSHOT_SUMMARY_CHARS = 1500;

function summarizeResult(result) {
  if (!result) return "";
  return String(result.answer || result.formatted || result.message || "").slice(0, SNAPSHOT_SUMMARY_CHARS);
}

function firstNextAction(result) {
  if (!result || !Array.isArray(result.next_actions) || !result.next_actions.length) return "";
  return String(result.next_actions[0]).slice(0, 300);
}

function snapshotFromActivity(activity) {
  return {
    activeTopic: String(activity.topic).slice(0, 500),
    lastSummary: summarizeResult(activity.result),
    nextBestAction: firstNextAction(activity.result),
    recentEvents: [`user (${activity.mode}): ${activity.topic}`.slice(0, 300)],
  };
}

const navItems = [
  { id: "home", label: "Home", icon: Home },
  { id: "chat", label: "Chat", icon: MessageCircle },
  { id: "profile", label: "Profile", icon: ShieldCheck },
  { id: "study", label: "Study", icon: BookOpen },
  { id: "achievements", label: "Achievements", short: "Awards", icon: Trophy },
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

      <PreviewModeBadge />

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
              <Icon size={17} aria-hidden="true" />
              <span className="nav-label">{item.label}</span>
              <span className="nav-label-short" aria-hidden="true">{item.short || item.label}</span>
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

function ResumeBanner({ homeState }) {
  if (!homeState?.has_previous_session) return null;

  return (
    <motion.aside
      className="resume-banner"
      initial="hidden"
      transition={{ duration: 0.3, ease: "easeOut" }}
      variants={fadeUp}
      viewport={sectionViewport}
      whileInView="visible"
    >
      <strong>Welcome back</strong>
      <span>{homeState.resume_message}</span>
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

function YggdrasilHero({ selectedRealmId, selectRealm, growthState }) {
  return (
    <motion.section
      animate="visible"
      aria-label="Yggdrasil learning world"
      className="yggdrasil-hero"
      initial="hidden"
      transition={{ duration: 0.42, ease: "easeOut" }}
      variants={fadeUp}
    >
      <svg className="world-tree-svg" viewBox="0 0 1200 760" aria-hidden="true">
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
              <em>{realmStatusLabel(realm, growthState)}</em>
            </span>
          </motion.button>
        );
      })}
    </motion.section>
  );
}

function SelectedDoorPanel({ selectedRealm, selectRealm, growthState }) {
  const Icon = selectedRealm.icon;
  const statusLabel = realmStatusLabel(selectedRealm, growthState);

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
          <span>{statusLabel}</span>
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

function StartHere({ userEmail, selectedMode, setSelectedMode, onActivity, prefill }) {
  const [message, setMessage] = useState("");
  const textareaRef = useRef(null);

  // A door picked from the action spiral fills the box and brings it into view.
  useEffect(() => {
    if (!prefill) return;
    setMessage(prefill.text);
    setSelectedMode("quick");
    const box = textareaRef.current;
    if (box) {
      const calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      box.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
      box.focus({ preventScroll: true });
    }
  }, [prefill]); // eslint-disable-line react-hooks/exhaustive-deps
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
      let outcome;

      if (selectedMode === "lesson") {
        outcome = await buildLesson(cleanMessage, level, goal, userEmail);
      } else if (selectedMode === "homework") {
        outcome = await reviewHomework(goal || cleanMessage, cleanMessage, userEmail);
      } else {
        outcome = await askQuickAnswer(cleanMessage, userEmail);
      }

      setResult(outcome);
      onActivity?.({
        topic: goal || cleanMessage,
        mode: selectedMode,
        result: outcome,
      });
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
        ref={textareaRef}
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

// Answers use **bold** markers. Render them as bold text (React escapes
// everything, so this never injects HTML) instead of showing asterisks.
function RichText({ text }) {
  return String(text)
    .split(/(\*\*[^*\n]+\*\*)/g)
    .map((part, index) =>
      part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
        <strong key={index}>{part.slice(2, -2)}</strong>
      ) : (
        part
      ),
    );
}

function ResultPanel({ result }) {
  const assignment = result.assignment;

  return (
    <section className="result-panel">
      <span className="result-status">{result.status}</span>
      <h3>{result.title || assignment?.topic || "OpenDoor result"}</h3>
      {result.answer && <pre><RichText text={result.answer} /></pre>}
      {result.message && <p>{result.message}</p>}
      {result.formatted && <pre><RichText text={result.formatted} /></pre>}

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
      {result.status !== "support" && result.status !== "blocked" && (
        <p className="source-note ai-note">
          OpenDoor can make mistakes. Check anything important, especially safety steps, with a trusted source.{" "}
          <a href={legalUrl("/ai-notice")} target="_blank" rel="noreferrer">More</a>
        </p>
      )}
    </section>
  );
}

const PHONE_QUERY = "(max-width: 760px)";

// True on phone-width screens; follows rotation and window resizing.
function useIsPhone() {
  const [isPhone, setIsPhone] = useState(() => window.matchMedia?.(PHONE_QUERY).matches ?? false);
  useEffect(() => {
    const query = window.matchMedia?.(PHONE_QUERY);
    if (!query) return undefined;
    const update = () => setIsPhone(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return isPhone;
}

function HomePage({
  selectedRealm,
  selectedRealmId,
  selectRealm,
  selectedMode,
  setSelectedMode,
  userEmail,
  homeState,
  growthState,
  onActivity,
}) {
  const isPhone = useIsPhone();
  const [prefill, setPrefill] = useState(null);
  const startHere = (
    <StartHere
      userEmail={userEmail}
      selectedMode={selectedMode}
      setSelectedMode={setSelectedMode}
      onActivity={onActivity}
      prefill={prefill}
    />
  );
  const spiral = <ActionSpiral onPick={(text) => setPrefill({ text, at: Date.now() })} />;

  // On a phone the question box comes right after the intro, so the first
  // screen is something to try, not a map to scroll past.
  return (
    <>
      <PageIntro />
      {isPhone && <ResumeBanner homeState={homeState} />}
      {isPhone && startHere}
      {isPhone && spiral}
      <FriendBetaBanner />
      {!isPhone && <ResumeBanner homeState={homeState} />}
      <YggdrasilHero selectedRealmId={selectedRealmId} selectRealm={selectRealm} growthState={growthState} />
      <SelectedDoorPanel selectedRealm={selectedRealm} selectRealm={selectRealm} growthState={growthState} />
      {!isPhone && startHere}
      {!isPhone && spiral}
      <ScrollSectionPreviews />
    </>
  );
}

function PreviewModeBadge() {
  if (!MOCK_MODE) return null;

  return (
    <div className="preview-mode-badge" role="status">
      Design preview — illustrative data, not a live account
    </div>
  );
}

const AGE_BLOCK_KEY = "opendoor_age_check";
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
  "November", "December"];

function readAgeBlock() {
  try {
    return localStorage.getItem(AGE_BLOCK_KEY) === "under13";
  } catch {
    return false;
  }
}

// Age from birth month and year. Nothing about the date is stored or sent:
// the server only hears "13 or older".
function ageFrom(month, year, now = new Date()) {
  let age = now.getFullYear() - Number(year);
  if (Number(month) > now.getMonth() + 1) age -= 1;
  return age;
}

// Kind stop screen for under-13s. Remembered on this device so going back
// and choosing another year doesn't get around it.
function AgeStop() {
  return (
    <section className="placeholder-page consent-gate">
      <span className="tiny-label">Thanks for your interest</span>
      <h2>OpenDoor isn't available for your age yet</h2>
      <p>
        OpenDoor is made for people 13 and older. A parent, guardian or teacher can help you find a learning app made
        for your age. Nothing you entered here was saved.
      </p>
    </section>
  );
}

// Shown before first use on this device, and again when the terms change.
// Nothing about the learner is stored until they accept, and progress
// saving stays off unless they tick it. New learners are first asked when
// they were born, without hinting at the age limit.
function ConsentGate({ userEmail, setUserEmail, onReady, termsChanged }) {
  const [email, setEmail] = useState(userEmail);
  const [agreed, setAgreed] = useState(false);
  const [remember, setRemember] = useState(false);
  const [birthMonth, setBirthMonth] = useState("");
  const [birthYear, setBirthYear] = useState("");
  const [ageBlocked, setAgeBlocked] = useState(readAgeBlock);
  const [status, setStatus] = useState("idle");
  const [message, setMessage] = useState("");
  const thisYear = new Date().getFullYear();
  const years = Array.from({ length: 101 }, (_, index) => thisYear - index);

  if (ageBlocked && !termsChanged) return <AgeStop />;

  async function start(event) {
    event.preventDefault();
    setMessage("");

    if (!termsChanged && ageFrom(birthMonth, birthYear) < 13) {
      try {
        localStorage.setItem(AGE_BLOCK_KEY, "under13");
      } catch {
        // Storage can be unavailable; the stop screen still shows now.
      }
      setAgeBlocked(true);
      return;
    }

    setStatus("working");
    try {
      if (termsChanged) {
        await acceptNewTerms(email);
      } else {
        const legal = await getLegalVersions();
        await claimLearner(email, legal.terms_version, remember, true);
      }
      setUserEmail(email.trim().toLowerCase());
      onReady();
    } catch (error) {
      setStatus("error");
      setMessage(error?.userMessage || "Couldn't set up this device. Try again.");
    }
  }

  return (
    <section className="placeholder-page consent-gate">
      <span className="tiny-label">{termsChanged ? "Updated terms" : "Before you start"}</span>
      <h2>{termsChanged ? "Our Terms or Privacy Policy changed" : "Your learning stays yours"}</h2>
      <ul className="consent-points">
        <li>Only this device can open your learning data. Someone typing your email elsewhere gets nothing.</li>
        <li>Your email isn't stored with your learning data, and notes about your mistakes are encrypted.</li>
        <li>You can download or erase everything from your Profile page, any time.</li>
        <li>
          OpenDoor is a learning aid and can be wrong. Check important or safety information with a trusted source (
          <a href={legalUrl("/ai-notice")} target="_blank" rel="noreferrer">AI notice</a>).
        </li>
      </ul>

      <form onSubmit={start} className="consent-form">
        {!termsChanged && (
          <fieldset className="side-section birth-date">
            <legend className="tiny-label">When were you born?</legend>
            <div className="birth-date-row">
              <label>
                <span className="visually-hidden">Birth month</span>
                <select className="side-input" required value={birthMonth} onChange={(event) => setBirthMonth(event.target.value)}>
                  <option value="">Month</option>
                  {MONTHS.map((name, index) => (
                    <option key={name} value={index + 1}>{name}</option>
                  ))}
                </select>
              </label>
              <label>
                <span className="visually-hidden">Birth year</span>
                <select className="side-input" required value={birthYear} onChange={(event) => setBirthYear(event.target.value)}>
                  <option value="">Year</option>
                  {years.map((year) => (
                    <option key={year} value={year}>{year}</option>
                  ))}
                </select>
              </label>
            </div>
          </fieldset>
        )}

        {!termsChanged && (
          <label className="side-section">
            <span className="tiny-label">Your email</span>
            <input
              className="side-input"
              type="email"
              required
              autoComplete="email"
              inputMode="email"
              placeholder="you@example.com"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
        )}

        <label className="consent-check">
          <input type="checkbox" checked={agreed} onChange={(event) => setAgreed(event.target.checked)} />
          <span>
            I've read and agree to the{" "}
            <a href={legalUrl("/terms")} target="_blank" rel="noreferrer">Terms of Service</a> and{" "}
            <a href={legalUrl("/privacy")} target="_blank" rel="noreferrer">Privacy Policy</a>. If I'm under 18, a parent
            or guardian agrees too.
          </span>
        </label>

        {!termsChanged && (
          <label className="consent-check">
            <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} />
            <span>
              Remember my progress (optional). OpenDoor keeps what you practise and where you got stuck so it can pick up
              where you left off. Leave this off and nothing about your learning is saved. You can change it later.
            </span>
          </label>
        )}

        <button className="primary-button" disabled={!agreed || status === "working"} type="submit">
          {status === "working" ? "Setting up..." : termsChanged ? "Accept and continue" : "Start learning"}
        </button>
        {message && <p className="error-note">{message}</p>}
      </form>
    </section>
  );
}

function PrivacySettingsCard({ userEmail, onDeleted }) {
  const [settings, setSettings] = useState(null);
  const [message, setMessage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getPrivacySettings(userEmail)
      .then(setSettings)
      .catch((error) => setMessage(error?.userMessage || "Couldn't load your privacy settings."));
  }, [userEmail]);

  async function change(changes) {
    if (changes.remember_progress === false && !window.confirm(
      "Turn off progress saving? Everything OpenDoor has saved about your learning will be erased now.",
    )) {
      return;
    }

    setBusy(true);
    try {
      const response = await updatePrivacySettings(userEmail, changes);
      setSettings((current) => ({ ...current, ...changes }));
      setMessage(response.message || "Saved.");
    } catch (error) {
      setMessage(error?.userMessage || "Couldn't save that setting.");
    } finally {
      setBusy(false);
    }
  }

  async function download() {
    setBusy(true);
    try {
      const response = await exportMyData(userEmail);
      const blob = new Blob([JSON.stringify(response.data, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "opendoor-my-data.json";
      link.click();
      URL.revokeObjectURL(link.href);
      setMessage("Downloaded everything OpenDoor stores about you.");
    } catch (error) {
      setMessage(error?.userMessage || "Couldn't prepare your download.");
    } finally {
      setBusy(false);
    }
  }

  async function eraseEverything() {
    setBusy(true);
    try {
      await deleteMyData(userEmail);
      onDeleted();
    } catch (error) {
      setMessage(error?.userMessage || "Couldn't erase your data. Try again.");
      setBusy(false);
    }
  }

  if (!settings) {
    return (
      <div className="data-deletion-card">
        <span className="tiny-label">Privacy</span>
        <p>{message || "Loading your privacy settings..."}</p>
      </div>
    );
  }

  return (
    <div className="data-deletion-card privacy-card">
      <span className="tiny-label">Privacy</span>

      <label className="consent-check">
        <input
          type="checkbox"
          checked={settings.remember_progress}
          disabled={busy}
          onChange={(event) => change({ remember_progress: event.target.checked })}
        />
        <span>Remember my progress between visits. Turning this off erases what's saved.</span>
      </label>

      <label className="side-section">
        <span className="tiny-label">Erase my learning history if I don't use OpenDoor for</span>
        <select
          disabled={busy}
          value={settings.retention_days}
          onChange={(event) => change({ retention_days: Number(event.target.value) })}
        >
          {(settings.retention_choices || [30, 90, 180, 365]).map((days) => (
            <option key={days} value={days}>{days} days</option>
          ))}
        </select>
      </label>

      <div className="mode-row">
        <button className="secondary-button" disabled={busy} onClick={download} type="button">
          Download my data
        </button>
        {!confirmDelete ? (
          <button className="secondary-button" disabled={busy} onClick={() => setConfirmDelete(true)} type="button">
            Erase everything
          </button>
        ) : (
          <button className="secondary-button danger-button" disabled={busy} onClick={eraseEverything} type="button">
            Yes, erase it all now
          </button>
        )}
      </div>
      {confirmDelete && (
        <p className="error-note"><strong>Permanent.</strong> This erases your learning history and this device's key straight away. It can't be undone.</p>
      )}
      {message && <p className="source-note">{message}</p>}
      <p className="source-note">
        <a href={legalUrl("/privacy")} target="_blank" rel="noreferrer">Privacy Policy</a> ·{" "}
        <a href={legalUrl("/terms")} target="_blank" rel="noreferrer">Terms of Service</a>
      </p>
    </div>
  );
}

const ACHIEVEMENT_ICONS = {
  sparkles: Sparkles,
  trophy: Trophy,
  pencil: PencilLine,
  route: Route,
  flower: Flower2,
  tree: TreeDeciduous,
};

// Real achievements from /api/achievements: locked until earned, with
// progress toward multi-step ones. Nothing is shown as earned that wasn't.
function AchievementsPanel({ userEmail }) {
  const [state, setState] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getAchievements(userEmail)
      .then(setState)
      .catch((problem) => setError(problem?.userMessage || "Couldn't load achievements."));
  }, [userEmail]);

  if (error) return <p className="error-note">{error}</p>;
  if (!state) return <p className="source-note">Loading achievements...</p>;

  const earned = state.achievements.filter((item) => item.unlocked).length;

  return (
    <>
      <p className="source-note">
        {state.remember_progress
          ? `${earned} of ${state.achievements.length} earned.`
          : "Progress saving is off, so achievements can't be earned. Turn on \"Remember my progress\" on your Profile page to start."}
      </p>
      <div className="achievement-grid">
        {state.achievements.map((item) => {
          const Icon = item.unlocked ? ACHIEVEMENT_ICONS[item.icon] || Trophy : Lock;
          return (
            <div
              className={`achievement-card ${item.unlocked ? "is-unlocked" : "is-locked"}`}
              key={item.achievement_id}
            >
              <Icon size={20} />
              <strong>{item.title}</strong>
              <span>{item.description}</span>
              <span className="achievement-status">
                {item.unlocked ? "Earned" : item.target > 1 ? `${item.progress} / ${item.target}` : "Locked"}
              </span>
            </div>
          );
        })}
      </div>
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
  const [userEmail, setUserEmail] = useState(rememberedLearnerEmail);
  const [homeState, setHomeState] = useState(null);
  const [growthState, setGrowthState] = useState(null);
  const [lastActivity, setLastActivity] = useState(null);
  const [apiStatus, setApiStatus] = useState(defaultApiStatus);
  const [learnerVersion, setLearnerVersion] = useState(0);
  const [termsChanged, setTermsChanged] = useState(false);

  const selectedRealm =
    realms.find((realm) => realm.id === selectedRealmId) || realms[1];

  // Save the session snapshot when the tab is closed or reloaded, not only
  // when "new session" is clicked, so the next visit can resume. keepalive
  // lets the request finish after the page is gone. Refs hold the latest
  // values for the listener; savedActivityRef stops saving the same
  // activity twice.
  const lastActivityRef = useRef(null);
  const userEmailRef = useRef(userEmail);
  const savedActivityRef = useRef(null);
  lastActivityRef.current = lastActivity;
  userEmailRef.current = userEmail;

  useEffect(() => {
    function saveOnLeave() {
      const activity = lastActivityRef.current;
      if (!activity?.topic || savedActivityRef.current === activity) return;

      savedActivityRef.current = activity;
      closeSession(userEmailRef.current, snapshotFromActivity(activity), { keepalive: true }).catch(() => {});
    }

    window.addEventListener("pagehide", saveOnLeave);
    return () => window.removeEventListener("pagehide", saveOnLeave);
  }, []);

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

  // learnerVersion changes after setup or erasure, so the key check reruns.
  const learnerReady = hasLearnerKey(userEmail) && learnerVersion >= 0;
  const showConsent = !MOCK_MODE && (!learnerReady || termsChanged);

  useEffect(() => {
    if (!learnerReady) {
      setHomeState(null);
      setGrowthState(null);
      return;
    }

    getHomeState(userEmail)
      .then((state) => {
        setTermsChanged(false);
        setHomeState(state);
      })
      .catch((error) => {
        if (error?.status === 428) {
          setTermsChanged(true);
          return;
        }
        if (error?.status === 401) {
          // The account no longer exists on the server (erased or reset):
          // drop the stale key so the learner can set up again.
          forgetLearnerKey(userEmail);
          setLearnerVersion((version) => version + 1);
          return;
        }
        setHomeState({
          profile_status: error?.status === "offline" ? "API offline" : "Can't open this learner",
          current_realm: "Midgard",
          has_previous_session: false,
        });
      });

    getGrowthState(userEmail)
      .then(setGrowthState)
      .catch(() => setGrowthState(null));
  }, [userEmail, learnerReady, learnerVersion]);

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

  function recordActivity(activity) {
    setLastActivity(activity);
  }

  async function startNewSession() {
    if (lastActivity?.topic && savedActivityRef.current !== lastActivity) {
      try {
        await closeSession(userEmail, snapshotFromActivity(lastActivity));
        savedActivityRef.current = lastActivity;
      } catch (error) {
        // Best-effort: a learner should always be able to start a fresh
        // session, even if the API is offline right now.
      }
    }

    sendFeedback("new_session_started", "React shell requested a new session.", null, userEmail).catch(() => {});

    setLastActivity(null);
    getHomeState(userEmail).then(setHomeState).catch(() => {});
    getGrowthState(userEmail).then(setGrowthState).catch(() => {});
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
        {showConsent && (
          <ConsentGate
            userEmail={userEmail}
            setUserEmail={setUserEmail}
            termsChanged={termsChanged && learnerReady}
            onReady={() => {
              setTermsChanged(false);
              setLearnerVersion((version) => version + 1);
            }}
          />
        )}
        {!showConsent && (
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
                homeState={homeState}
                growthState={growthState}
                onActivity={recordActivity}
              />
            </PageFrame>
          )}

          {currentPage === "chat" && (
            <PageFrame pageId="chat">
              <PlaceholderPage title="Chat">
                <StartHere
                  userEmail={userEmail}
                  selectedMode={selectedMode}
                  setSelectedMode={setSelectedMode}
                  onActivity={recordActivity}
                />
              </PlaceholderPage>
            </PageFrame>
          )}

          {currentPage === "profile" && (
            <PageFrame pageId="profile">
              <PlaceholderPage title="Profile">
                <p>Signed in on this device as {userEmail}.</p>
                <PrivacySettingsCard userEmail={userEmail} onDeleted={() => setLearnerVersion((v) => v + 1)} />
              </PlaceholderPage>
            </PageFrame>
          )}

          {currentPage === "study" && (
            <PageFrame pageId="study">
              <PlaceholderPage title="Study Path">
                <StartHere
                  userEmail={userEmail}
                  selectedMode={selectedMode}
                  setSelectedMode={setSelectedMode}
                  onActivity={recordActivity}
                />
              </PlaceholderPage>
            </PageFrame>
          )}

          {currentPage === "achievements" && (
            <PageFrame pageId="achievements">
              <PlaceholderPage title="Achievements">
                <AchievementsPanel userEmail={userEmail} />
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
        )}
      </section>
    </main>
  );
}
