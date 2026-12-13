export const VIEWS = ["board", "bible", "audio", "mix"];

export const SLOT_FIELDS = {
  llm: ["llm_profile", "llm_model"],
  image: ["image_provider", "image_model"],
  video: ["video_provider", "video_model"],
  tts: ["tts_profile", "tts_model"],
};

export const EMPTY_PINS = Object.fromEntries(Object.values(SLOT_FIELDS).flat().map((field) => [field, ""]));

export function pinsFromEngine(engine) {
  const pins = { ...EMPTY_PINS };
  if (!engine) return pins;
  for (const [kind, [profileField, modelField]] of Object.entries(SLOT_FIELDS)) {
    const slot = engine[kind];
    if (!slot) continue;
    if (slot.source === "project") pins[profileField] = slot.profile || "";
    if (slot.model_source === "project") pins[modelField] = slot.model || "";
  }
  return pins;
}
export const PIPELINE = ["brief", "bible", "still", "clip", "vo", "bgm", "mix"];

export function pipelineState(project) {
  const panels = project?.panels || [];
  const still =
    [...(project?.characters || []), ...(project?.scenes || []), ...(project?.objects || [])].some((r) => r.image_url) ||
    panels.some((p) => p.still_url);
  return {
    brief: Boolean(project?.brief),
    bible: (project?.characters || []).length > 0,
    still,
    clip: panels.some((p) => p.clip_url),
    vo: (project?.vo_lines || []).some((v) => v.takes?.length),
    bgm: (project?.music_cues || []).some((c) => c.audio_url),
    mix: (project?.jobs || []).some((j) => j.type === "mix" && j.status === "done"),
  };
}

export function kindForFile(file) {
  if (file.type.startsWith("video/")) return "source_video";
  if (file.type.startsWith("audio/")) return "source_audio";
  return "source_still";
}
