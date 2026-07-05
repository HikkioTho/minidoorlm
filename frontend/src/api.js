export const API_BASE = import.meta.env.VITE_OPENDOOR_API || "http://127.0.0.1:8000";
export const API_OFFLINE_MESSAGE =
  "Python API is offline. Start it with: uvicorn backend_api:app --reload --port 8000";

const API_KEY = import.meta.env.VITE_OPENDOOR_API_KEY || "";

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

async function getJson(path) {
  return requestJson(path, {
    headers: requestHeaders(),
  });
}

async function postJson(path, payload) {
  return requestJson(path, {
    method: "POST",
    headers: requestHeaders({
      "Content-Type": "application/json",
    }),
    body: JSON.stringify(payload),
  });
}

export function getApiHealth() {
  return getJson("/api/health");
}

export function getHomeState(userEmail) {
  return getJson(`/api/home?user_email=${encodeURIComponent(userEmail)}`);
}

export function askQuickAnswer(message, userEmail) {
  return postJson("/api/quick-answer", {
    message,
    user_email: userEmail,
  });
}

export function buildLesson(topic, level, goal, userEmail) {
  return postJson("/api/lesson", {
    topic,
    level,
    goal,
    user_email: userEmail,
    use_sources: true,
  });
}

export function reviewHomework(topic, response, userEmail) {
  return postJson("/api/homework-review", {
    topic,
    response,
    user_email: userEmail,
  });
}

export function sendFeedback(eventType, message, rating, userEmail, metadata = {}) {
  return postJson("/api/feedback", {
    event_type: eventType,
    message,
    rating,
    user_email: userEmail,
    metadata,
  });
}
