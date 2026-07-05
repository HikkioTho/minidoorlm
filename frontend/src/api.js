const API_BASE = import.meta.env.VITE_OPENDOOR_API || "http://127.0.0.1:8000";
const API_KEY = import.meta.env.VITE_OPENDOOR_API_KEY || "";

function requestHeaders(extraHeaders = {}) {
  return {
    ...extraHeaders,
    ...(API_KEY ? { "X-OpenDoor-API-Key": API_KEY } : {}),
  };
}

async function getJson(path) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: requestHeaders(),
  });

  if (!response.ok) {
    throw new Error(`API error ${response.status}`);
  }

  return response.json();
}

async function postJson(path, payload) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: requestHeaders({
      "Content-Type": "application/json",
    }),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(`API error ${response.status}`);
  }

  return response.json();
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
