async function req(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || res.statusText);
  }
  return res.json();
}

export const api = {
  listProjects: () => req("/api/projects"),
  createProject: (body) => req("/api/projects", { method: "POST", body: JSON.stringify(body) }),
  getProject: (id) => req(`/api/projects/${id}`),
  patchProject: (id, body) =>
    req(`/api/projects/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  chat: (id, content, step = "story") =>
    req(`/api/projects/${id}/messages`, { method: "POST", body: JSON.stringify({ content, step }) }),
  patchPanel: (id, panelId, body) =>
    req(`/api/projects/${id}/panels/${panelId}`, { method: "PATCH", body: JSON.stringify(body) }),
  job: (id, type, targetId = "") =>
    req(`/api/projects/${id}/jobs`, { method: "POST", body: JSON.stringify({ type, target_id: targetId }) }),
  getJob: (projectId, jobId) => req(`/api/projects/${projectId}/jobs/${jobId}`),
  engines: () => req("/api/engines"),
  engineModels: (kind, profile) =>
    req(`/api/engines/${kind}/${encodeURIComponent(profile)}/models`),
  deleteProject: (id) => req(`/api/projects/${id}`, { method: "DELETE" }),
  createCard: (id, body) => req(`/api/projects/${id}/cards`, { method: "POST", body: JSON.stringify(body) }),
  patchCard: (id, kind, cardId, body) =>
    req(`/api/projects/${id}/cards/${kind}/${cardId}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteCard: (id, kind, cardId) => req(`/api/projects/${id}/cards/${kind}/${cardId}`, { method: "DELETE" }),
  createPanel: (id, body) => req(`/api/projects/${id}/panels`, { method: "POST", body: JSON.stringify(body) }),
  selectVersion: (id, versionId) =>
    req(`/api/projects/${id}/versions/${versionId}/select`, { method: "POST", body: "{}" }),
  deleteAsset: (id, assetId) => req(`/api/projects/${id}/assets/${assetId}`, { method: "DELETE" }),
  readAsset: (id, assetId, body) =>
    req(`/api/projects/${id}/assets/${assetId}/read`, { method: "POST", body: JSON.stringify(body) }),
  uploadAsset: (id, file, kind = "source_still", step = "story") => {
    const body = new FormData();
    body.append("file", file);
    const query = `kind=${encodeURIComponent(kind)}&step=${encodeURIComponent(step)}`;
    return req(`/api/projects/${id}/assets?${query}`, { method: "POST", body });
  },
};

export function jobsPending(project) {
  return (project?.jobs || []).some((j) => j.status === "queued" || j.status === "running");
}

export function isVideoUrl(url) {
  return /\.(mp4|webm|mov)(\?|$)/i.test(url || "");
}

export function isAudioUrl(url) {
  return /\.(wav|mp3|m4a|ogg)(\?|$)/i.test(url || "");
}

export function isImageUrl(url) {
  return /\.(png|jpe?g|webp|gif)(\?|$)/i.test(url || "") || (url && !isVideoUrl(url) && !isAudioUrl(url));
}
