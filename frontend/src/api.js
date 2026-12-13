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
  uploadAsset: (id, file, kind = "source_still") => {
    const body = new FormData();
    body.append("file", file);
    return req(`/api/projects/${id}/assets?kind=${encodeURIComponent(kind)}`, { method: "POST", body });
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
