export const STEPS = [
  {
    id: "story",
    label: "Story",
    blurb: "Write what the short is about. You can also read an uploaded picture.",
  },
  {
    id: "world",
    label: "Characters and places",
    blurb: "Select a person, place, or prop and write its prompt. A person can appear in a shot. A place is a location. A prop is an object.",
    settings: "image",
    references: true,
    jobs: [
      {
        type: "regen_character_still",
        label: "Make character pictures",
        help: "Uses the selected person's prompt. If none is selected, each person uses their own prompt.",
        needsCard: "character",
      },
      {
        type: "regen_scene_still",
        label: "Make place pictures",
        help: "Uses the selected place's prompt. If none is selected, each place uses its own prompt.",
        needsCard: "scene",
      },
      {
        type: "regen_object_still",
        label: "Make prop pictures",
        help: "Uses the selected prop's prompt. If none is selected, each prop uses its own prompt.",
        needsCard: "object",
      },
    ],
  },
  {
    id: "shot_image",
    label: "Shot image",
    blurb: "Make one picture for the selected shot. This is the frame, not the video.",
    settings: "image",
    references: true,
    jobs: [
      {
        type: "regen_panel_still",
        label: "Make this shot's picture",
        help: "Uses the image size and quality on this page.",
        needsShot: true,
      },
    ],
  },
  {
    id: "shot_video",
    label: "Shot video",
    blurb: "Turn the selected shot into a short video. The picture stays on Shot image.",
    settings: "video",
    references: true,
    jobs: [
      {
        type: "regen_panel_clip",
        label: "Make this shot's video",
        help: "Uses the length, resolution, and shape on this page.",
        needsShot: true,
      },
    ],
  },
  {
    id: "voice",
    label: "Voice",
    blurb: "Write the spoken lines here, then generate the audio.",
    settings: "voice",
    jobs: [{ type: "regen_vo_audio", label: "Generate the spoken lines", help: "Uses the voice, speed, emotion, and file type on this page." }],
  },
  {
    id: "music",
    label: "Music",
    blurb: "Generate the background music for the short.",
    settings: "music",
    jobs: [
      {
        type: "regen_bgm",
        label: "Generate the music",
        help: "Uses the Music engine. reapi models: suno-music, suno-sounds, mureka-v9-song, seed-audio-1-5-text-to-audio.",
      },
    ],
  },
  {
    id: "final",
    label: "Final film",
    blurb: "Combine the shot videos, spoken lines, and music into one film.",
    jobs: [{ type: "mix", label: "Combine into the film", help: "Needs at least one shot video." }],
  },
];

export function stepById(id) {
  return STEPS.find((step) => step.id === id) || STEPS[0];
}

export function jobTarget(job, card, shot) {
  if (job.needsShot) return shot?.id || "";
  if (job.needsCard && card?.kind === job.needsCard) return card.id;
  return "";
}

export function findCard(project, cardKey) {
  if (!project || !cardKey) return null;
  const [kind, id] = cardKey.split(":");
  const list = kind === "character" ? project.characters : kind === "scene" ? project.scenes : project.objects;
  const row = (list || []).find((item) => item.id === id);
  return row ? { ...row, kind } : null;
}

export const SLOT_FIELDS = {
  llm: ["llm_profile", "llm_model"],
  image: ["image_provider", "image_model"],
  video: ["video_provider", "video_model"],
  tts: ["tts_profile", "tts_model"],
  music: ["music_profile", "music_model"],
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
export function stepDone(project) {
  const panels = project?.panels || [];
  return {
    story: Boolean(project?.brief),
    world: (project?.characters || []).length > 0,
    shot_image: panels.some((panel) => panel.still_url),
    shot_video: panels.some((panel) => panel.clip_url && /\.(mp4|webm|mov)(\?|$)/i.test(panel.clip_url)),
    voice: (project?.vo_lines || []).some((line) => line.takes?.length),
    music: (project?.music_cues || []).some((cue) => cue.audio_url),
    final: (project?.jobs || []).some((job) => job.type === "mix" && job.status === "done"),
  };
}

export function nextHint(project) {
  const done = stepDone(project);
  const pending = STEPS.find((step) => !done[step.id]);
  if (!pending) return "Final film is ready. You can open any step.";
  return `Next: ${pending.label}. ${pending.blurb}`;
}

export function kindForFile(file) {
  if (file.type.startsWith("video/")) return "source_video";
  if (file.type.startsWith("audio/")) return "source_audio";
  return "source_still";
}
