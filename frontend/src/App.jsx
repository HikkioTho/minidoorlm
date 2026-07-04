import { useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  DoorOpen,
  Hammer,
  Home,
  Map,
  MessageCircle,
  Route,
  ShieldCheck,
  Sparkles,
  Trophy,
} from "lucide-react";
import {
  askQuickAnswer,
  buildLesson,
  getHomeState,
  reviewHomework,
  sendFeedback,
} from "./api.js";

const realms = [
  {
    id: "quick",
    realm: "Alfheim",
    title: "Quick Answer",
    description: "Light questions, small explanations, fast sparks.",
    x: 24,
    y: 34,
    icon: MessageCircle,
    branch: "M 50 80 C 42 64, 34 48, 24 34",
  },
  {
    id: "study",
    realm: "Midgard",
    title: "Study Path",
    description: "Build lessons, practice tasks, and next steps.",
    x: 39,
    y: 23,
    icon: BookOpen,
    branch: "M 50 79 C 46 60, 43 42, 39 23",
  },
  {
    id: "weak",
    realm: "Niflheim",
    title: "Weak Spots",
    description: "Repair confusion, forgetting risk, and skipped prerequisites.",
    x: 21,
    y: 58,
    icon: ShieldCheck,
    branch: "M 50 83 C 39 77, 29 68, 21 58",
  },
  {
    id: "achievements",
    realm: "Asgard",
    title: "Achievements",
    description: "Unlocked doors, milestones, streaks, and builder progress.",
    x: 62,
    y: 23,
    icon: Trophy,
    branch: "M 50 79 C 54 60, 58 42, 62 23",
  },
  {
    id: "homework",
    realm: "Svartalfheim",
    title: "Homework Forge",
    description: "Submit homework, explanations, or Feynman checks.",
    x: 78,
    y: 38,
    icon: Hammer,
    branch: "M 50 80 C 58 63, 68 50, 78 38",
  },
  {
    id: "challenge",
    realm: "Jotunheim",
    title: "Challenge Path",
    description: "Harder tasks and deeper questions when ready.",
    x: 79,
    y: 61,
    icon: Route,
    branch: "M 50 83 C 62 78, 71 70, 79 61",
  },
];

const navItems = [
  { id: "home", label: "Home", icon: Home },
  { id: "chat", label: "Chat", icon: MessageCircle },
  { id: "profile", label: "Profile", icon: ShieldCheck },
  { id: "study", label: "Study", icon: BookOpen },
  { id: "achievements", label: "Achievements", icon: Trophy },
  { id: "rules", label: "Rules", icon: Map },
];

function Sidebar({
  currentPage,
  setCurrentPage,
  currentRealm,
  userEmail,
  setUserEmail,
  profileStatus,
  startNewSession,
}) {
  return (
    <aside className="sidebar">
      <div className="brand-block">
        <div className="brand-mark">
          <DoorOpen size={22} />
        </div>
        <div>
          <div className="brand-name">OpenDoor</div>
          <div className="brand-sub">local beta</div>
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

      <div className="status-card">
        <span className="tiny-label">Current door</span>
        <strong>
          {currentRealm.realm} / {currentRealm.title}
        </strong>
        <span>{currentRealm.description}</span>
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
              onClick={() => setCurrentPage(item.id)}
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

function YggdrasilMap({ selectedRealm, setSelectedRealm }) {
  const [nodePositions, setNodePositions] = useState(
    Object.fromEntries(realms.map((realm) => [realm.id, { x: realm.x, y: realm.y }])),
  );
  const [dragging, setDragging] = useState(null);

  function updateNodePosition(event, realmId) {
    const bounds = event.currentTarget.closest(".tree-stage").getBoundingClientRect();
    const x = Math.min(88, Math.max(12, ((event.clientX - bounds.left) / bounds.width) * 100));
    const y = Math.min(72, Math.max(14, ((event.clientY - bounds.top) / bounds.height) * 100));
    setNodePositions((current) => ({
      ...current,
      [realmId]: { x, y },
    }));
  }

  return (
    <section className="tree-stage" aria-label="Yggdrasil learning map">
      <div className="grain" />
      <svg className="tree-svg" viewBox="0 0 100 100" preserveAspectRatio="none">
        <defs>
          <linearGradient id="trunk" x1="0" x2="1" y1="0" y2="1">
            <stop offset="0%" stopColor="#f1d7c6" />
            <stop offset="55%" stopColor="#a78393" />
            <stop offset="100%" stopColor="#6f536f" />
          </linearGradient>
          <linearGradient id="branch" x1="0" x2="1" y1="0" y2="0">
            <stop offset="0%" stopColor="#dcc0dc" />
            <stop offset="55%" stopColor="#efc5bd" />
            <stop offset="100%" stopColor="#a7b08e" />
          </linearGradient>
        </defs>
        <path className="root-line" d="M 50 93 C 38 94, 27 96, 14 98" />
        <path className="root-line" d="M 50 93 C 62 94, 74 96, 90 98" />
        <path className="trunk-shadow" d="M 49 95 C 47 82, 47 70, 49 58 C 51 45, 50 35, 48 24" />
        <path className="trunk" d="M 51 95 C 50 82, 51 69, 52 58 C 53 45, 52 35, 50 24" />
        {realms.map((realm) => {
          const position = nodePositions[realm.id];
          const branchPath = `M 50 80 C ${(50 + position.x) / 2} ${(78 + position.y) / 2}, ${
            (50 + position.x * 1.32) / 2
          } ${(58 + position.y) / 2}, ${position.x} ${position.y}`;
          return (
            <path
              className={`branch ${selectedRealm.id === realm.id ? "active" : ""}`}
              d={branchPath}
              key={realm.id}
            />
          );
        })}
      </svg>

      <div className="tree-copy">
        <span className="eyebrow">Yggdrasil map</span>
        <h1>Choose the door, then type below.</h1>
        <p>OpenDoor keeps the clear input as the main action while the world becomes the learner map.</p>
      </div>

      {realms.map((realm) => {
        const Icon = realm.icon;
        const position = nodePositions[realm.id];
        return (
          <button
            className={`realm-node ${selectedRealm.id === realm.id ? "active" : ""}`}
            key={realm.id}
            onClick={() => setSelectedRealm(realm)}
            onPointerDown={(event) => {
              setDragging(realm.id);
              event.currentTarget.setPointerCapture(event.pointerId);
            }}
            onPointerMove={(event) => {
              if (dragging === realm.id) updateNodePosition(event, realm.id);
            }}
            onPointerUp={() => setDragging(null)}
            style={{ left: `${position.x}%`, top: `${position.y}%` }}
            type="button"
          >
            <span className="node-icon">
              <Icon size={16} />
            </span>
            <span>
              <small>{realm.realm}</small>
              <strong>{realm.title}</strong>
            </span>
          </button>
        );
      })}
    </section>
  );
}

function SelectedRealmPanel({ realm, setCurrentPage }) {
  const Icon = realm.icon;
  const targetPage = realm.id === "quick" ? "chat" : realm.id === "homework" ? "study" : realm.id;

  return (
    <section className="selected-panel">
      <div className="panel-icon">
        <Icon size={20} />
      </div>
      <div>
        <span className="eyebrow">Selected door</span>
        <h2>
          {realm.realm} / {realm.title}
        </h2>
        <p>{realm.description}</p>
      </div>
      <button className="secondary-button" onClick={() => setCurrentPage(targetPage)} type="button">
        Open Door
      </button>
    </section>
  );
}

function StartHere({ userEmail, selectedMode, setSelectedMode }) {
  const [message, setMessage] = useState("");
  const [goal, setGoal] = useState("");
  const [level, setLevel] = useState("Beginner");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  function handleMessageKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      runOpenDoor();
    }
  }

  async function runOpenDoor() {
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
      setResult({
        status: "api_error",
        title: "API connection issue",
        answer: "The React shell is running, but the Python API is not reachable yet.",
        error: error.message,
      });
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="start-panel">
      <div className="panel-heading">
        <span className="eyebrow">Start here</span>
        <h2>What do you want to learn, ask, or review?</h2>
        <p>This stays the main entry point. The tree chooses context; this box starts work.</p>
      </div>

      <textarea
        value={message}
        onChange={(event) => setMessage(event.target.value)}
        onKeyDown={handleMessageKeyDown}
        placeholder="Example: what is 2+2, build a beginner lesson on circuits, or review my homework answer"
      />

      <div className="mode-row">
        <button
          className={selectedMode === "quick" ? "active" : ""}
          onClick={() => setSelectedMode("quick")}
          type="button"
        >
          Quick Answer
        </button>
        <button
          className={selectedMode === "lesson" ? "active" : ""}
          onClick={() => setSelectedMode("lesson")}
          type="button"
        >
          Build Lesson
        </button>
        <button
          className={selectedMode === "homework" ? "active" : ""}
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
        <button className="primary-button" onClick={runOpenDoor} type="button">
          {loading ? "Running..." : "Run OpenDoor"}
          <Sparkles size={16} />
        </button>
        <button className="secondary-button" onClick={() => setMessage("")} type="button">
          Clear
        </button>
      </div>

      {result && <ResultPanel result={result} />}
    </section>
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
      {result.error && <p className="error-note">{result.error}</p>}
    </section>
  );
}

function HomePage({ selectedRealm, setSelectedRealm, selectedMode, setSelectedMode, userEmail, setCurrentPage }) {
  return (
    <>
      <section className="page-intro">
        <span className="eyebrow">OpenDoor</span>
        <h1>Open the door. Find your house.</h1>
        <p>A learner-modeling platform with an AI tutor sitting on top.</p>
      </section>

      <YggdrasilMap selectedRealm={selectedRealm} setSelectedRealm={setSelectedRealm} />
      <SelectedRealmPanel realm={selectedRealm} setCurrentPage={setCurrentPage} />

      <StartHere
        userEmail={userEmail}
        selectedMode={selectedMode}
        setSelectedMode={setSelectedMode}
      />

      <section className="quiet-card">
        <h3>No profile yet</h3>
        <p>
          Quick answers work now. Create a profile when you want OpenDoor to adapt to goals,
          level, weak spots, and review timing.
        </p>
      </section>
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
  const [selectedRealm, setSelectedRealm] = useState(realms[1]);
  const [selectedMode, setSelectedMode] = useState("quick");
  const [userEmail, setUserEmail] = useState("local_beta_user@example.local");
  const [homeState, setHomeState] = useState(null);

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

  const currentRealm = useMemo(() => selectedRealm, [selectedRealm]);

  function startNewSession() {
    sendFeedback("new_session_started", "React shell requested a new session.", null, userEmail).catch(() => {});
  }

  return (
    <main className="app-shell">
      <Sidebar
        currentPage={currentPage}
        setCurrentPage={setCurrentPage}
        currentRealm={currentRealm}
        userEmail={userEmail}
        setUserEmail={setUserEmail}
        profileStatus={homeState?.profile_status}
        startNewSession={startNewSession}
      />

      <section className="content-shell">
        {currentPage === "home" && (
          <HomePage
            selectedRealm={selectedRealm}
            setSelectedRealm={setSelectedRealm}
            selectedMode={selectedMode}
            setSelectedMode={setSelectedMode}
            userEmail={userEmail}
            setCurrentPage={setCurrentPage}
          />
        )}

        {currentPage === "chat" && (
          <PlaceholderPage title="Chat">
            <StartHere userEmail={userEmail} selectedMode="quick" setSelectedMode={setSelectedMode} />
          </PlaceholderPage>
        )}

        {currentPage === "profile" && (
          <PlaceholderPage title="Profile">
            <p>
              Profile editor moves here next. Normal users will only see their own profile.
              Admin views stay gated through the Python access helpers.
            </p>
          </PlaceholderPage>
        )}

        {currentPage === "study" && (
          <PlaceholderPage title="Study Path">
            <StartHere userEmail={userEmail} selectedMode="lesson" setSelectedMode={setSelectedMode} />
          </PlaceholderPage>
        )}

        {currentPage === "achievements" && (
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
        )}

        {currentPage === "rules" && (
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
        )}
      </section>
    </main>
  );
}
