// Production builds talk to the same origin that served the page (the API
// serves the built app), so no other host is ever contacted. Local dev
// uses the separate Python server unless VITE_OPENDOOR_API says otherwise.
export const API_BASE =
  import.meta.env.VITE_OPENDOOR_API ?? (import.meta.env.PROD ? "" : "http://127.0.0.1:8000");
export const API_OFFLINE_MESSAGE =
  "Python API is offline. Start it with: uvicorn backend_api:app --reload --port 8000";

const API_KEY = import.meta.env.VITE_OPENDOOR_API_KEY || "";

// Design-preview mode only. VITE_OPENDOOR_MOCK=true swaps every network
// call below for canned data so the UI can be reviewed without a running
// Python backend. It is never the default for `npm run dev` or a real
// deploy — only for a one-off static preview build. Every value here is
// clearly illustrative, not a claim about what a real account has.
export const MOCK_MODE = import.meta.env.VITE_OPENDOOR_MOCK === "true";
const mockDelay = (value, ms = 260) => new Promise((resolve) => setTimeout(() => resolve(value), ms));

export function hasConfiguredApiKey() {
  return Boolean(API_KEY);
}

export class OpenDoorApiError extends Error {
  constructor({ status, title, userMessage, tryNext, path }) {
    super(userMessage);
    this.name = "OpenDoorApiError";
    this.status = status;
    this.title = title;
    this.userMessage = userMessage;
    this.tryNext = tryNext;
    this.path = path;
  }
}

function requestHeaders(extraHeaders = {}) {
  return {
    ...extraHeaders,
    ...(API_KEY ? { "X-OpenDoor-API-Key": API_KEY } : {}),
  };
}

function cleanDetail(value) {
  if (!value) return "";

  const raw = typeof value === "string" ? value : value.detail || value.message || "";
  return String(raw)
    .replace(/[A-Z]:\\[^\s]+/g, "[local path]")
    .replace(/\/[^\s]+\/[^\s]+/g, "[local path]")
    .slice(0, 240);
}

async function readErrorDetail(response) {
  try {
    return cleanDetail(await response.json());
  } catch {
    try {
      return cleanDetail(await response.text());
    } catch {
      return "";
    }
  }
}

function offlineError(path) {
  return new OpenDoorApiError({
    status: "offline",
    title: "Python API is offline",
    userMessage: API_OFFLINE_MESSAGE,
    tryNext: "Start the backend, then retry the action.",
    path,
  });
}

async function requestJson(path, options = {}) {
  let response;

  try {
    response = await fetch(`${API_BASE}${path}`, options);
  } catch {
    throw offlineError(path);
  }

  if (!response.ok) {
    const detail = await readErrorDetail(response);
    const isAuthError = response.status === 401 || response.status === 403;
    const isTooLarge = response.status === 413;
    const isRateLimited = response.status === 429;

    throw new OpenDoorApiError({
      status: response.status,
      title: isAuthError ? "API key required" : "API request failed",
      userMessage:
        detail ||
        (isAuthError
          ? "The Python API requires an API key for this request."
          : "OpenDoor could not complete that API request."),
      tryNext: isAuthError
        ? "Set VITE_OPENDOOR_API_KEY to match OPENDOOR_API_KEY, then restart the frontend."
        : isTooLarge
          ? "Shorten the input and try again."
          : isRateLimited
            ? "Wait a moment, then try again."
            : "Check that the Python backend is running, then try again.",
      path,
    });
  }

  return response.json();
}

async function getJson(path, extraHeaders = {}) {
  return requestJson(path, {
    headers: requestHeaders(extraHeaders),
  });
}

async function postJson(path, payload, { keepalive = false, headers = {} } = {}) {
  return requestJson(path, {
    method: "POST",
    keepalive,
    headers: requestHeaders({
      "Content-Type": "application/json",
      ...headers,
    }),
    body: JSON.stringify(payload),
  });
}

// ---------- Learner device key ----------
// The backend only opens a learner's data for the device that set the
// email up. That device keeps the key here; it is sent as a header (never
// in a URL) with every request for this learner's data.

const LEARNER_STORE = "opendoor.learners.v1";
const LAST_LEARNER = "opendoor.lastLearner.v1";

function readLearnerStore() {
  try {
    const parsed = JSON.parse(localStorage.getItem(LEARNER_STORE) || "{}");
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function writeLearnerStore(store) {
  try {
    localStorage.setItem(LEARNER_STORE, JSON.stringify(store));
  } catch {
    // Storage blocked (private mode): the key lives only for this tab.
  }
}

const memoryKeys = {};

function normalizeEmail(email) {
  return String(email || "").trim().toLowerCase();
}

export function getLearnerKey(email) {
  const id = normalizeEmail(email);
  return memoryKeys[id] || readLearnerStore()[id] || "";
}

function saveLearnerKey(email, key) {
  const id = normalizeEmail(email);
  memoryKeys[id] = key;
  writeLearnerStore({ ...readLearnerStore(), [id]: key });
  try {
    localStorage.setItem(LAST_LEARNER, id);
  } catch {
    // Storage blocked: the app asks again next visit.
  }
}

// The learner who last set up on this device, so a reload opens their
// learning instead of the sign-up screen. Empty when nobody has.
export function rememberedLearnerEmail() {
  if (MOCK_MODE) return "preview@example.com";
  let last = "";
  try {
    last = localStorage.getItem(LAST_LEARNER) || "";
  } catch {
    return "";
  }
  if (last && getLearnerKey(last)) return last;
  return Object.keys(readLearnerStore())[0] || "";
}

export function forgetLearnerKey(email) {
  const id = normalizeEmail(email);
  delete memoryKeys[id];
  const store = readLearnerStore();
  delete store[id];
  writeLearnerStore(store);
  try {
    if (localStorage.getItem(LAST_LEARNER) === id) localStorage.removeItem(LAST_LEARNER);
  } catch {
    // Nothing to clean up.
  }
}

export function hasLearnerKey(email) {
  return MOCK_MODE || Boolean(getLearnerKey(email));
}

function learnerHeaders(email) {
  const key = getLearnerKey(email);
  return {
    "X-OpenDoor-Learner": normalizeEmail(email),
    ...(key ? { "X-OpenDoor-Learner-Key": key } : {}),
  };
}

export function getLegalVersions() {
  if (MOCK_MODE) return mockDelay({ ok: true, terms_version: "preview", privacy_version: "preview" });
  return getJson("/api/legal");
}

export function legalUrl(path) {
  return `${API_BASE}${path}`;
}

export async function claimLearner(email, termsVersion, rememberProgress, ageThirteenOrOlder) {
  if (MOCK_MODE) return mockDelay({ ok: true, learner_key: "preview" });

  const response = await postJson("/api/learner/claim", {
    user_email: normalizeEmail(email),
    accept_terms_version: termsVersion,
    remember_progress: Boolean(rememberProgress),
    age_13_or_older: Boolean(ageThirteenOrOlder),
  });
  saveLearnerKey(email, response.learner_key);
  return response;
}

export function acceptNewTerms(email) {
  return postJson("/api/learner/accept-terms", {}, { headers: learnerHeaders(email) });
}

export function getAchievements(email) {
  if (MOCK_MODE) {
    return mockDelay({
      ok: true,
      remember_progress: true,
      achievements: [
        { achievement_id: "spark", title: "Spark", description: "Ask your first question.", icon: "sparkles", unlocked: true, progress: 1, target: 1 },
        { achievement_id: "first_door", title: "First Door Opened", description: "Build your first lesson.", icon: "trophy", unlocked: false, progress: 0, target: 1 },
        { achievement_id: "curious_mind", title: "Curious Mind", description: "Ask 10 questions.", icon: "sparkles", unlocked: false, progress: 4, target: 10 },
      ],
    });
  }
  return getJson("/api/achievements", learnerHeaders(email));
}

export function getPrivacySettings(email) {
  if (MOCK_MODE) {
    return mockDelay({ ok: true, remember_progress: true, retention_days: 180, retention_choices: [30, 90, 180, 365] });
  }
  return getJson("/api/privacy/settings", learnerHeaders(email));
}

export function updatePrivacySettings(email, changes) {
  if (MOCK_MODE) return mockDelay({ ok: true, ...changes, message: "Saved (design preview)." });
  return postJson("/api/privacy/settings", changes, { headers: learnerHeaders(email) });
}

export function exportMyData(email) {
  if (MOCK_MODE) return mockDelay({ ok: true, data: { note: "Design preview: no real data." } });
  return getJson("/api/privacy/export", learnerHeaders(email));
}

export async function deleteMyData(email) {
  if (MOCK_MODE) return mockDelay({ ok: true, status: "deleted", message: "Erased (design preview)." });

  const response = await postJson("/api/privacy/delete", {}, { headers: learnerHeaders(email) });
  forgetLearnerKey(email);
  return response;
}

export function getApiHealth() {
  if (MOCK_MODE) {
    return mockDelay({
      ok: true,
      app: "OpenDoor React API",
      mode: "design_preview",
      security: { api_key_required: false, allowed_origins: [], rate_limit_per_minute: 60, max_request_bytes: 250000 },
    });
  }

  return getJson("/api/health");
}

export function getHomeState(userEmail) {
  if (MOCK_MODE) {
    return mockDelay({
      brand: "OpenDoor",
      tagline: "Open the door. Find your house.",
      user_email: userEmail,
      profile_status: "Returning learner",
      current_realm: "Midgard",
      has_previous_session: true,
      resume_message:
        "Last time you were working on SQL JOINs. You were still shaky on NULL handling. Want to continue with review NULL handling, or work on something different?",
      last_active_topic: "SQL JOINs",
    });
  }

  return getJson("/api/home", learnerHeaders(userEmail));
}

export function askQuickAnswer(message, userEmail) {
  if (MOCK_MODE) {
    return mockDelay({
      status: "answered",
      title: "Quick Answer",
      answer: `This is a preview answer for: "${message}". Real answers come from the quick-answer engine once the Python API is running.`,
      next_actions: ["Explain simpler", "Give example", "Quiz me", "Build lesson"],
      source_note: "Design preview — not a live model response.",
    });
  }

  return postJson(
    "/api/quick-answer",
    { message, user_email: userEmail },
    { headers: learnerHeaders(userEmail) },
  );
}

export function buildLesson(topic, level, goal, userEmail) {
  if (MOCK_MODE) {
    return mockDelay({
      status: "built",
      title: topic,
      answer: `Preview lesson outline for "${topic}" at ${level} level.`,
      next_actions: ["Answer learning questions", "Do active recall", "Submit a Feynman explanation"],
      source_note: "Design preview — not a live lesson build.",
    });
  }

  return postJson(
    "/api/lesson",
    { topic, level, goal, user_email: userEmail, use_sources: true },
    { headers: learnerHeaders(userEmail) },
  );
}

export function reviewHomework(topic, response, userEmail) {
  if (MOCK_MODE) {
    return mockDelay({
      status: "reviewed",
      formatted: "Review label: needs_more_detail\nScore: 5/9\n\nStrengths:\n- The response includes reasoning.",
      next_actions: ["Revise once using one example"],
      source_note: "Design preview — not a live grading result.",
    });
  }

  return postJson(
    "/api/homework-review",
    { topic, response, user_email: userEmail },
    { headers: learnerHeaders(userEmail) },
  );
}

export function sendFeedback(eventType, message, rating, userEmail, metadata = {}) {
  if (MOCK_MODE) {
    return mockDelay({ ok: true, status: "logged" }, 80);
  }

  return postJson("/api/feedback", {
    event_type: eventType,
    message,
    rating,
    user_email: userEmail,
    metadata,
  });
}

export function closeSession(userEmail, snapshot, options = {}) {
  if (MOCK_MODE) {
    return mockDelay({ ok: true, status: "saved", session_id: "preview-session" }, 80);
  }

  return postJson("/api/session/close", {
    user_email: userEmail,
    active_topic: snapshot.activeTopic || "",
    last_summary: snapshot.lastSummary || "",
    weak_spots: snapshot.weakSpots || [],
    strong_spots: snapshot.strongSpots || [],
    recent_events: snapshot.recentEvents || [],
    next_best_action: snapshot.nextBestAction || "",
  }, { ...options, headers: learnerHeaders(userEmail) });
}

export function getGrowthState(userEmail) {
  if (MOCK_MODE) {
    // Illustrative only: shows what a learner with activity across every
    // realm would look like. Today, real wiring only records evidence
    // from homework review — see backend_api.py's /api/growth/state.
    return mockDelay({
      ok: true,
      user_email: userEmail,
      has_growth_data: true,
      realms: {
        homework: { label: "63% mastery", value: 0.63, concept_count: 6 },
        study: { label: "2 due for review", value: 2, concept_count: 6 },
        weak: { label: "3 weak spots", value: 3, concept_count: 6 },
        achievements: { label: "1 in flower", value: 1, concept_count: 6 },
      },
      domains: {
        quick: { average_mastery: 0.82, average_application: 0.1, concept_count: 6, dominant_stage: "flower" },
        study: { average_mastery: 0.58, average_application: 0.2, concept_count: 4, dominant_stage: "bud" },
        weak: { average_mastery: 0.21, average_application: 0.0, concept_count: 3, dominant_stage: "sprout" },
        achievements: { average_mastery: 0.9, average_application: 0.4, concept_count: 5, dominant_stage: "fruit" },
        homework: { average_mastery: 0.63, average_application: 0.05, concept_count: 2, dominant_stage: "bud" },
        challenge: { average_mastery: 0.32, average_application: 0.0, concept_count: 2, dominant_stage: "leaf" },
      },
    });
  }

  return getJson("/api/growth/state", learnerHeaders(userEmail));
}
