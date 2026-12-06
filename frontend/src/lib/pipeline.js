export const VIEWS = ["board", "bible", "audio", "mix"];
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
