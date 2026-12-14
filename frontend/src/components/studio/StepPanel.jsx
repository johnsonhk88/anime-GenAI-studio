import { useEffect, useRef, useState } from "react";

import { isAudioUrl, isVideoUrl } from "@/api.js";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { jobTarget, stepById } from "@/lib/pipeline.js";

const FIELD = "w-full rounded-sm border border-rule bg-stage px-1.5 py-1 font-mono text-[10px] text-print outline-none focus:border-tungsten";

function referenceChoices(project, step) {
  const choices = [];
  for (const asset of project?.assets || []) {
    if ((asset.step || "") !== step) continue;
    if (isVideoUrl(asset.url) || isAudioUrl(asset.url)) continue;
    choices.push({ token: `asset:${asset.id}`, label: asset.original_name || "Upload", url: asset.url });
  }
  if (step !== "world") {
    for (const row of project?.characters || []) {
      if (row.image_url) {
        choices.push({
          token: `character:${row.id}`,
          label: `Person · ${row.name}`,
          url: row.image_url,
          versions: (row.versions || []).filter((version) => version.kind === "image"),
        });
      }
    }
    for (const row of project?.scenes || []) {
      if (row.image_url) {
        choices.push({
          token: `scene:${row.id}`,
          label: `Place · ${row.name}`,
          url: row.image_url,
          versions: (row.versions || []).filter((version) => version.kind === "image"),
        });
      }
    }
    for (const row of project?.objects || []) {
      if (row.image_url) {
        choices.push({
          token: `object:${row.id}`,
          label: `Prop · ${row.name}`,
          url: row.image_url,
          versions: (row.versions || []).filter((version) => version.kind === "image"),
        });
      }
    }
  }
  if (step === "shot_video") {
    for (const panel of project?.panels || []) {
      const versions = (panel.versions || []).filter((version) => version.kind === "still" || version.kind === "clip");
      if (panel.still_url || versions.length) {
        choices.push({
          token: `panel:${panel.id}`,
          label: `Shot image ${panel.order}`,
          url: panel.still_url || versions.find((version) => version.current)?.url || versions[0]?.url,
          versions,
        });
      }
    }
  }
  return choices;
}

function JobNote({ project, types }) {
  const job = [...(project?.jobs || [])].reverse().find((item) => types.includes(item.type));
  if (!job) return null;
  const rows = job.result?.stills || job.result?.clips || job.result?.takes || [];
  const note = rows.find((row) => row.note)?.note || job.error;
  if (!note) return null;
  return <p className="whitespace-pre-wrap font-mono text-[11px] text-danger">{note}</p>;
}

function VersionChoices({ versions, onPreview, onUse }) {
  const rows = versions || [];
  if (!rows.length) return null;
  return (
    <div className="mt-1 flex gap-1 overflow-auto">
      {rows.map((version, index) => (
        <div key={version.id || `${version.path}-${index}`} className={version.current ? "border border-tungsten" : "border border-rule"}>
          <button
            type="button"
            title={`Preview version ${index + 1}`}
            onClick={() =>
              onPreview?.({
                url: version.url,
                original_name: `Version ${index + 1}`,
                object_uri: "",
                versionId: version.id,
                current: version.current,
                versions: rows,
              })
            }
          >
            <img src={version.url} alt="" className="h-8 w-12 object-cover" />
          </button>
          {version.current ? (
            <span className="block text-center font-mono text-[9px] text-tungsten">Current</span>
          ) : (
            version.id && (
              <button type="button" className="block w-full font-mono text-[9px] text-tungsten" onClick={() => onUse?.(version.id)}>
                Use
              </button>
            )
          )}
        </div>
      ))}
    </div>
  );
}

function isPicture(asset) {
  if (!asset?.url) return false;
  if (isVideoUrl(asset.url) || isAudioUrl(asset.url)) return false;
  const type = asset.content_type || "";
  return !type.startsWith("video/") && !type.startsWith("audio/");
}

function previewOf(choice) {
  return {
    url: choice.url,
    original_name: choice.label,
    object_uri: "",
    versions: choice.versions || [],
    versionId: (choice.versions || []).find((version) => version.current)?.id || "",
    current: true,
  };
}

function StepFiles({ step, project, allowReferences, onRender, onUpload, onPreview, onSelectVersion, onDelete, onRead, busy }) {
  const inputRef = useRef(null);
  const [failed, setFailed] = useState({});
  const [picked, setPicked] = useState("");
  const [readPrompt, setReadPrompt] = useState("");
  const uploads = (project?.assets || []).filter((asset) => (asset.step || "") === step);
  const selected = new Set((project?.render?.references || {})[step] || []);
  const choices = allowReferences ? referenceChoices(project, step) : [];
  const pickedAsset = uploads.find((asset) => asset.id === picked);
  const canRead = step === "story" || step === "world" || step === "shot_image";

  function toggle(token) {
    const current = (project?.render?.references || {})[step] || [];
    const next = current.includes(token) ? current.filter((item) => item !== token) : [...current, token];
    onRender({ references: { ...(project?.render?.references || {}), [step]: next } });
  }

  return (
    <div className="mt-3 border-t border-rule pt-3">
      <p className="m-0 font-mono text-[10px] uppercase tracking-wide text-mute">Uploads for this step</p>
      <p className="mb-2 mt-1 text-[12px] text-mute">Stored in the object store for this step only.</p>
      <Button type="button" disabled={!project} onClick={() => inputRef.current?.click()}>
        Upload file
      </Button>
      <input
        ref={inputRef}
        type="file"
        hidden
        accept="image/*,video/*,audio/*"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onUpload(file);
          event.target.value = "";
        }}
      />
      <ul className="mt-2 list-none p-0">
        {uploads.map((asset) => (
          <li key={asset.id} className={`mb-1 flex items-start gap-1 ${picked === asset.id ? "bg-stage" : ""}`}>
            <button
              type="button"
              className="flex min-w-0 flex-1 items-center gap-2 text-left"
              onClick={() => {
                setPicked(asset.id);
                onPreview(asset);
              }}
            >
              {asset.url && !failed[asset.id] && !isVideoUrl(asset.url) && !isAudioUrl(asset.url) ? (
                <img src={asset.url} alt="" className="h-10 w-14 bg-black object-cover" onError={() => setFailed((current) => ({ ...current, [asset.id]: true }))} />
              ) : (
                <span className="grid h-10 w-14 place-items-center bg-black font-mono text-[9px] text-mute">
                  {failed[asset.id] ? "failed" : asset.kind}
                </span>
              )}
              <span className="min-w-0">
                <em className="block truncate font-mono text-[10px] not-italic">{asset.original_name}</em>
                <em className="block truncate font-mono text-[9px] not-italic text-mute">{failed[asset.id] ? "Could not load this preview." : asset.object_uri}</em>
              </span>
            </button>
            <button type="button" className="shrink-0 font-mono text-[10px] text-danger" onClick={() => onDelete(asset.id)}>
              Delete
            </button>
          </li>
        ))}
      </ul>
      {canRead && pickedAsset && isPicture(pickedAsset) && (
        <div className="mt-2">
          <Textarea
            value={readPrompt}
            onChange={(event) => setReadPrompt(event.target.value)}
            placeholder="Name the people and the place"
            aria-label="Picture reading prompt"
            disabled={busy}
          />
          <Button type="button" className="mt-1" disabled={busy} onClick={() => onRead(pickedAsset.id, readPrompt)}>
            Read this picture
          </Button>
        </div>
      )}
      {allowReferences && (
        <div className="mt-3">
          <p className="m-0 font-mono text-[10px] uppercase tracking-wide text-mute">Reference pictures</p>
          <p className="mb-1 mt-1 text-[12px] text-mute">
            Tick several pictures to use them. Click a picture to preview it, then Use a version to make that file current. Leave them unticked for text only. Cloud providers need a public URL or the job stays text only and says so.
          </p>
          {choices.length === 0 && <p className="text-[12px] text-mute">No pictures to use yet.</p>}
          {choices.map((choice) => (
            <div key={choice.token} className="mt-2 flex items-start gap-2">
              <input
                type="checkbox"
                className="mt-3"
                checked={selected.has(choice.token)}
                onChange={() => toggle(choice.token)}
                aria-label={`Use ${choice.label}`}
              />
              <button type="button" className="shrink-0" onClick={() => onPreview(previewOf(choice))} title={`Preview ${choice.label}`}>
                <img src={choice.url} alt="" className="h-12 w-16 bg-black object-cover" />
              </button>
              <div className="min-w-0 flex-1">
                <button type="button" className="truncate text-left text-[12px]" onClick={() => onPreview(previewOf(choice))}>
                  {choice.label}
                </button>
                <VersionChoices versions={choice.versions} onPreview={onPreview} onUse={onSelectVersion} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Setting({ label, value, options, onChange }) {
  return (
    <label className="grid grid-cols-[88px_minmax(0,1fr)] items-center gap-2">
      <span className="font-mono text-[10px] uppercase tracking-wide text-mute">{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)} className={FIELD}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function StepPanel({
  step,
  project,
  selected,
  busy,
  error,
  draft,
  pending,
  onDraft,
  onSend,
  onJob,
  onRender,
  onDuration,
  onUpload,
  onPreview,
  onSelectVersion,
  card,
  onPatchCard,
  onCreateCard,
  onDeleteCard,
  onDeleteAsset,
  onRead,
  onCreatePanel,
  onPatchPanel,
}) {
  const page = stepById(step);
  const end = useRef(null);
  const messages = (project?.messages || []).filter((message) => (message.step || "story") === step);
  const render = project?.render || {};
  const [cardName, setCardName] = useState("");
  const [cardPrompt, setCardPrompt] = useState("");
  const [shotPrompt, setShotPrompt] = useState("");
  const [newName, setNewName] = useState("");
  const [shotName, setShotName] = useState("");
  const label = card?.kind === "character" ? "Person" : card?.kind === "scene" ? "Place" : "Prop";

  useEffect(() => {
    setCardName(card?.name || "");
    setCardPrompt(card?.prompt || "");
  }, [card?.id, card?.name, card?.prompt]);

  useEffect(() => {
    setShotPrompt(selected?.prompt || "");
  }, [selected?.id, selected?.prompt]);

  async function saveDrafts() {
    if (card) {
      const body = {};
      const nextName = cardName.trim();
      if (nextName && nextName !== card.name) body.name = nextName;
      if (cardPrompt !== (card.prompt || "")) body.prompt = cardPrompt;
      if (Object.keys(body).length) await onPatchCard(card.kind, card.id, body);
    }
    if (step !== "shot_image" && step !== "shot_video") return selected?.id || "";
    if (selected) {
      if (shotPrompt !== (selected.prompt || "")) await onPatchPanel(selected.id, { prompt: shotPrompt });
      return selected.id;
    }
    if (!shotPrompt.trim() && !shotName.trim()) return "";
    const created = await onCreatePanel(shotName.trim() || "Shot 1", shotPrompt);
    setShotName("");
    return created?.id || "";
  }

  async function run(job) {
    try {
      const shotId = await saveDrafts();
      const target = job.needsShot ? shotId || selected?.id || "" : jobTarget(job, card, selected);
      if (job.needsShot && !target) return;
      onJob(job.type, target);
    } catch {
      // The page already shows the error.
    }
  }

  async function addCard(kind) {
    try {
      await onCreateCard(kind, newName.trim());
      setNewName("");
    } catch {
      // The page already shows the error.
    }
  }

  async function addShot() {
    try {
      await onCreatePanel(shotName.trim() || "Shot 1", shotPrompt);
      setShotName("");
    } catch {
      // The page already shows the error.
    }
  }

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length, pending, busy]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto border-b border-rule px-4 py-3">
        <p className="m-0 font-mono text-[11px] uppercase tracking-[0.12em] text-mute">{page.label}</p>
        <p className="mb-0 mt-1 text-[13px] text-print">{page.blurb}</p>
        {page.settings === "image" && (
          <div className="mt-3 space-y-1.5">
            <Setting
              label="Size"
              value={render.image_size || "1024x1024"}
              options={[
                { value: "1024x1024", label: "Square 1024" },
                { value: "1536x1024", label: "Wide 1536×1024" },
                { value: "1024x1536", label: "Tall 1024×1536" },
                { value: "1280x720", label: "Wide 1280×720" },
                { value: "720x1280", label: "Tall 720×1280" },
              ]}
              onChange={(image_size) => onRender({ image_size })}
            />
            <Setting
              label="Quality"
              value={render.image_quality || ""}
              options={[
                { value: "", label: "Model default" },
                { value: "low", label: "Low, cheaper" },
                { value: "medium", label: "Medium" },
                { value: "high", label: "High" },
              ]}
              onChange={(image_quality) => onRender({ image_quality })}
            />
          </div>
        )}
        {page.settings === "video" && (
          <div className="mt-3 space-y-1.5">
            <label className="grid grid-cols-[88px_minmax(0,1fr)] items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-wide text-mute">Length</span>
              <input
                type="number"
                min="4"
                max="15"
                step="1"
                disabled={!selected}
                value={selected?.duration || 5}
                onChange={(event) => onDuration(Number(event.target.value))}
                className={FIELD}
                aria-label="Shot video length"
              />
            </label>
            <Setting
              label="Resolution"
              value={render.video_resolution || "720p"}
              options={[
                { value: "480p", label: "480p, draft" },
                { value: "720p", label: "720p" },
                { value: "1080p", label: "1080p" },
              ]}
              onChange={(video_resolution) => onRender({ video_resolution })}
            />
            <Setting
              label="Shape"
              value={render.video_aspect || "16:9"}
              options={[
                { value: "16:9", label: "Wide 16:9" },
                { value: "9:16", label: "Tall 9:16" },
                { value: "1:1", label: "Square 1:1" },
              ]}
              onChange={(video_aspect) => onRender({ video_aspect })}
            />
          </div>
        )}
        {page.settings === "voice" && (
          <div className="mt-3 space-y-1.5">
            <label className="grid grid-cols-[88px_minmax(0,1fr)] items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-wide text-mute">Voice</span>
              <input
                key={render.voice_id || "English_Trustworthy_Man"}
                defaultValue={render.voice_id || "English_Trustworthy_Man"}
                onBlur={(event) => onRender({ voice_id: event.target.value.trim() })}
                className={FIELD}
                aria-label="Voice id"
              />
            </label>
            <Setting
              label="Speed"
              value={render.voice_speed || "1"}
              options={[
                { value: "0.8", label: "Slower" },
                { value: "1", label: "Normal" },
                { value: "1.2", label: "Faster" },
                { value: "1.5", label: "Fast" },
              ]}
              onChange={(voice_speed) => onRender({ voice_speed })}
            />
            <Setting
              label="Emotion"
              value={render.voice_emotion || ""}
              options={[
                { value: "", label: "None" },
                { value: "calm", label: "Calm" },
                { value: "happy", label: "Happy" },
                { value: "sad", label: "Sad" },
                { value: "angry", label: "Angry" },
              ]}
              onChange={(voice_emotion) => onRender({ voice_emotion })}
            />
            <Setting
              label="File"
              value={render.voice_format || "wav"}
              options={[
                { value: "wav", label: "WAV" },
                { value: "mp3", label: "MP3" },
              ]}
              onChange={(voice_format) => onRender({ voice_format })}
            />
          </div>
        )}
        {page.settings === "music" && (
          <div className="mt-3 space-y-1.5">
            <Textarea
              key={render.music_prompt || "music-prompt"}
              defaultValue={render.music_prompt || ""}
              aria-label="Music prompt"
              placeholder="Instrumental score prompt, for example: rainy night, low strings, no vocals"
              disabled={busy}
              className="min-h-16"
              onBlur={(event) => onRender({ music_prompt: event.target.value.trim() })}
            />
            <Setting
              label="Vocals"
              value={render.music_instrumental || "true"}
              options={[
                { value: "true", label: "Instrumental" },
                { value: "false", label: "With vocals" },
              ]}
              onChange={(music_instrumental) => onRender({ music_instrumental })}
            />
            <Setting
              label="Version"
              value={render.music_version || "V6"}
              options={[
                { value: "V6", label: "Suno V6" },
                { value: "V6_MINI", label: "Suno V6 mini" },
                { value: "V6_WILD", label: "Suno V6 wild" },
              ]}
              onChange={(music_version) => onRender({ music_version })}
            />
            <Setting
              label="Length"
              value={render.music_duration || "30"}
              options={[
                { value: "10", label: "10 seconds" },
                { value: "20", label: "20 seconds" },
                { value: "30", label: "30 seconds" },
                { value: "45", label: "45 seconds" },
                { value: "60", label: "60 seconds" },
              ]}
              onChange={(music_duration) => onRender({ music_duration })}
            />
          </div>
        )}
        <StepFiles
          step={step}
          project={project}
          allowReferences={page.references}
          onRender={onRender}
          onUpload={onUpload}
          onPreview={onPreview}
          onSelectVersion={onSelectVersion}
          onDelete={onDeleteAsset}
          onRead={onRead}
          busy={busy}
        />
        {step === "world" && (
          <div className="mt-3 space-y-1.5">
            <input
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
              placeholder="Name"
              aria-label="New card name"
              className={FIELD}
            />
            <div className="flex flex-wrap gap-1">
              <Button type="button" disabled={busy || !newName.trim()} onClick={() => addCard("character")}>
                Add person
              </Button>
              <Button type="button" disabled={busy || !newName.trim()} onClick={() => addCard("scene")}>
                Add place
              </Button>
              <Button type="button" disabled={busy || !newName.trim()} onClick={() => addCard("object")}>
                Add prop
              </Button>
            </div>
            {card ? (
              <>
                <input
                  value={cardName}
                  aria-label="Card name"
                  className={FIELD}
                  onChange={(event) => setCardName(event.target.value)}
                  onBlur={() => saveDrafts().catch(() => {})}
                />
                <Button type="button" disabled={busy} onClick={() => onDeleteCard(card)}>
                  Delete this card
                </Button>
              </>
            ) : (
              <p className="text-[12px] text-mute">Add a person, place, or prop, then write its picture prompt below.</p>
            )}
          </div>
        )}
      </div>

      <div className="shrink-0 space-y-2 border-b border-rule bg-panel px-4 py-2">
        {(step === "world" || step === "shot_image" || step === "shot_video") && (
          <div>
            <p className="m-0 font-mono text-[10px] uppercase tracking-wide text-mute">
              {step === "shot_video" ? "Video prompt" : "Picture prompt"}
            </p>
            <Textarea
              value={step === "world" ? cardPrompt : shotPrompt}
              aria-label={step === "shot_video" ? "Video prompt" : "Picture prompt"}
              placeholder={
                step === "world"
                  ? card
                    ? `Picture prompt for ${card.name}`
                    : "Select a person, place, or prop"
                  : step === "shot_video"
                    ? "Video prompt for this shot"
                    : "Picture prompt for this shot"
              }
              disabled={busy || (step === "world" && !card)}
              className="mt-1 min-h-16"
              onChange={(event) => (step === "world" ? setCardPrompt(event.target.value) : setShotPrompt(event.target.value))}
              onBlur={() => saveDrafts().catch(() => {})}
            />
            {(step === "shot_image" || step === "shot_video") && (
              <div className="mt-1 flex gap-1">
                <input
                  value={shotName}
                  onChange={(event) => setShotName(event.target.value)}
                  placeholder={selected ? "New shot name" : "Shot name"}
                  aria-label="New shot name"
                  className={FIELD}
                />
                <Button type="button" disabled={busy || !project || (!shotName.trim() && !shotPrompt.trim())} onClick={addShot}>
                  Add shot
                </Button>
              </div>
            )}
            <p className="mb-0 mt-1 text-[12px] text-mute">
              {step === "world"
                ? card
                  ? `${label} · ${card.name}`
                  : "Select a person, place, or prop."
                : selected
                  ? selected.caption || "Selected shot"
                  : "Leaving this box creates the shot and saves the prompt."}
            </p>
          </div>
        )}
        {(page.jobs || []).map((job) => (
          <div key={job.type}>
            <Button
              disabled={busy || !project || (job.needsShot && !selected && !shotPrompt.trim())}
              onClick={() => run(job)}
            >
              {job.label}
            </Button>
            <p className="mb-0 mt-1 text-[12px] text-mute">
              {job.needsCard && card?.kind === job.needsCard ? `Uses ${card.name}'s prompt only.` : job.help}
            </p>
          </div>
        ))}
        <JobNote project={project} types={(page.jobs || []).map((job) => job.type)} />
      </div>

      <div className="max-h-32 min-h-16 shrink-0 overflow-auto px-4 py-2">
        <p className="mb-2 font-mono text-[11px] uppercase tracking-[0.12em] text-mute">This step's chat</p>
        {messages.length === 0 && !pending && (
          <p className="text-[13px] text-mute">No messages on this step yet.</p>
        )}
        {messages.map((message) => (
          <article key={message.id} className="mb-2">
            <p className="m-0 font-mono text-[10px] uppercase text-mute">{message.role === "user" ? "You" : "Director"}</p>
            <p className="m-0 whitespace-pre-wrap text-[13px] text-print">{message.content}</p>
          </article>
        ))}
        {pending && (
          <article className="mb-2">
            <p className="m-0 font-mono text-[10px] uppercase text-mute">You</p>
            <p className="m-0 text-[13px] text-print">{pending}</p>
          </article>
        )}
        {busy && <p className="font-mono text-[11px] text-tungsten">Working on this step…</p>}
        {error && <p className="whitespace-pre-wrap font-mono text-[11px] text-danger">{error}</p>}
        <div ref={end} />
      </div>

      <form className="shrink-0 border-t border-rule px-4 py-2" onSubmit={onSend}>
        <Textarea
          value={draft}
          onChange={(event) => onDraft(event.target.value)}
          placeholder={page.id === "story" ? "Write the story…" : `Ask for a change on ${page.label}…`}
          disabled={!project || busy}
          className="min-h-14"
        />
        <Button type="submit" variant="primary" className="mt-2" disabled={!project || busy || !draft.trim()}>
          {busy ? "Working…" : "Send"}
        </Button>
      </form>
    </div>
  );
}
