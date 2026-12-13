import { useEffect, useMemo, useRef, useState } from "react";

import { api } from "@/api.js";

const KINDS = [
  { id: "llm", label: "LLM" },
  { id: "image", label: "Image" },
  { id: "video", label: "Video" },
  { id: "tts", label: "Voice" },
  { id: "music", label: "Music" },
];

const FIELD = "w-full min-w-0 rounded-sm border border-rule bg-stage px-1.5 py-1 font-mono text-[10px] text-print outline-none focus:border-tungsten disabled:opacity-45";

function ModelSearch({ id, value, options, loading, error, disabled, onCommit }) {
  const [text, setText] = useState(value || "");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const box = useRef(null);

  useEffect(() => {
    setText(value || "");
  }, [value]);

  const matches = useMemo(() => {
    const rows = options || [];
    const typed = text.trim();
    const needle = typed && typed !== (value || "").trim() ? typed.toLowerCase() : "";
    const filtered = needle ? rows.filter((model) => model.toLowerCase().includes(needle)) : rows;
    return filtered.slice(0, 80);
  }, [text, options, value]);

  function pick(model) {
    setText(model);
    setOpen(false);
    if (model !== (value || "")) onCommit(model);
  }

  function revert() {
    setText(value || "");
    setOpen(false);
  }

  return (
    <div className="relative min-w-0" ref={box}>
      <input
        value={text}
        disabled={disabled}
        onFocus={(event) => {
          setOpen(true);
          setActive(0);
          event.currentTarget.select();
        }}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onBlur={() => {
          window.setTimeout(() => {
            if (!box.current?.contains(document.activeElement)) revert();
          }, 120);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setOpen(true);
            setActive((index) => Math.min(index + 1, Math.max(matches.length - 1, 0)));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((index) => Math.max(index - 1, 0));
          } else if (e.key === "Enter") {
            e.preventDefault();
            const chosen = matches[active] || text.trim();
            if (chosen) pick(chosen);
          } else if (e.key === "Escape") {
            e.preventDefault();
            revert();
          }
        }}
        className={FIELD}
        placeholder={loading ? "Loading models…" : "Search models"}
        title={value || "Search this provider's models"}
        aria-label={`${id} model`}
        aria-expanded={open}
        aria-autocomplete="list"
        role="combobox"
      />
      {open && !disabled && (
        <ul
          className="absolute right-0 z-30 mt-1 max-h-52 w-[240px] overflow-auto border border-rule bg-panel py-1 shadow-lg"
          role="listbox"
          aria-label={`${id} results`}
        >
          <li className="px-2 py-1 font-mono text-[9px] uppercase tracking-wide text-mute">
            {loading ? "Loading…" : `${options?.length || 0} from provider`}
            {error ? " · catalog unavailable" : ""}
          </li>
          {matches.map((model, index) => (
            <li key={model}>
              <button
                type="button"
                role="option"
                aria-selected={index === active}
                className={`block w-full truncate px-2 py-1 text-left font-mono text-[10px] ${
                  index === active ? "bg-stage text-tungsten" : "text-print hover:bg-stage"
                }`}
                onMouseDown={(e) => {
                  e.preventDefault();
                  pick(model);
                }}
                onMouseEnter={() => setActive(index)}
              >
                {model}
              </button>
            </li>
          ))}
          {!loading && matches.length === 0 && (
            <li className="px-2 py-1 font-mono text-[10px] text-mute">No models match. Enter saves this id.</li>
          )}
        </ul>
      )}
    </div>
  );
}

const PROFILE_FIELD = {
  llm: "llm_profile",
  image: "image_provider",
  video: "video_provider",
  tts: "tts_profile",
  music: "music_profile",
};
const MODEL_FIELD = {
  llm: "llm_model",
  image: "image_model",
  video: "video_model",
  tts: "tts_model",
  music: "music_model",
};

export function EngineBar({ project, engines, mode, pins = {}, busy, onMode, onSlot }) {
  const [models, setModels] = useState({});
  const loaded = useRef(new Set());
  const activeMode = mode || engines?.default_mode || Object.keys(engines?.modes || {})[0] || "";

  const current = useMemo(() => {
    if (!engines?.modes?.[activeMode]) return null;
    return Object.fromEntries(
      KINDS.map((kind) => {
        const modeProfile = engines.modes[activeMode][kind.id];
        const pinnedProfile = pins[PROFILE_FIELD[kind.id]] || "";
        const profileId = pinnedProfile || modeProfile;
        const profile = (engines.slots?.[kind.id] || []).find((item) => item.id === profileId);
        const pinnedModel = pins[MODEL_FIELD[kind.id]] || "";
        return [
          kind.id,
          {
            profile: profileId,
            model: pinnedModel || profile?.default_model || "",
            source: pinnedProfile ? "project" : "mode",
          },
        ];
      }),
    );
  }, [engines, activeMode, pins]);

  useEffect(() => {
    if (!current) return;
    for (const kind of KINDS) {
      const profile = current[kind.id]?.profile;
      if (!profile) continue;
      const key = `${kind.id}:${profile}`;
      if (loaded.current.has(key)) continue;
      loaded.current.add(key);
      api
        .engineModels(kind.id, profile)
        .then((result) =>
          setModels((prev) => ({
            ...prev,
            [key]: { models: result.models || [], source: result.source || "", error: result.error || "" },
          })),
        )
        .catch((err) => setModels((prev) => ({ ...prev, [key]: { models: [], error: err.message || "unavailable" } })));
    }
  }, [current]);

  if (!engines) {
    return (
      <div className="border-b border-rule px-4 py-3">
        <p className="font-mono text-[10px] text-mute">Loading engines…</p>
      </div>
    );
  }

  return (
    <div className="border-b border-rule px-4 py-3">
      <div className="mb-2 flex items-center justify-between">
        <p className="m-0 font-mono text-[11px] uppercase tracking-[0.12em] text-mute">Engine</p>
        {engines.mock_providers && (
          <span className="font-mono text-[9px] uppercase tracking-wide text-danger">mock</span>
        )}
      </div>

      <label className="mb-2 grid grid-cols-[54px_minmax(0,1fr)] items-center gap-2">
        <span className="font-mono text-[10px] uppercase tracking-wide text-mute">Mode</span>
        <select
          value={activeMode}
          onChange={(e) => onMode(e.target.value)}
          disabled={busy}
          className={FIELD}
          aria-label="Execution mode"
        >
          {Object.keys(engines.modes || {}).map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
      </label>

      <div className="space-y-1.5">
        {KINDS.map((kind) => {
          const slot = current?.[kind.id];
          const profiles = engines.slots?.[kind.id] || [];
          const catalog = models[`${kind.id}:${slot?.profile}`] || {};
          const options = catalog.models || [];
          return (
            <div key={kind.id} className="grid grid-cols-[54px_minmax(0,1fr)] items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-wide text-mute">{kind.label}</span>
              <div className="grid grid-cols-[96px_minmax(0,1fr)] gap-1">
                <select
                  value={slot?.profile || ""}
                  onChange={(e) => {
                    const profile = profiles.find((item) => item.id === e.target.value);
                    onSlot(kind.id, {
                      profile: e.target.value,
                      model: profile?.default_model || "",
                    });
                  }}
                  disabled={busy}
                  className={FIELD}
                  title={slot?.source ? `source: ${slot.source}` : ""}
                  aria-label={`${kind.label} provider`}
                >
                  {profiles.map((profile) => (
                    <option key={profile.id} value={profile.id} disabled={!profile.implemented}>
                      {profile.id}
                      {profile.ready ? "" : " · no key"}
                    </option>
                  ))}
                </select>
                <ModelSearch
                  id={`engine-model-${kind.id}`}
                  value={slot?.model || ""}
                  options={options}
                  loading={!catalog.models && !catalog.error}
                  error={catalog.error || ""}
                  disabled={busy}
                  onCommit={(model) => onSlot(kind.id, { model })}
                />
              </div>
            </div>
          );
        })}
      </div>

      <p className="mb-0 mt-2 font-mono text-[10px] text-mute">
        {project ? "Saved on this project." : "New projects use this engine."}
      </p>
    </div>
  );
}
