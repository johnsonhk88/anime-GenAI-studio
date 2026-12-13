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
      if (row.image_url) choices.push({ token: `character:${row.id}`, label: `Person · ${row.name}`, url: row.image_url });
    }
    for (const row of project?.scenes || []) {
      if (row.image_url) choices.push({ token: `scene:${row.id}`, label: `Place · ${row.name}`, url: row.image_url });
    }
    for (const row of project?.objects || []) {
      if (row.image_url) choices.push({ token: `object:${row.id}`, label: `Prop · ${row.name}`, url: row.image_url });
    }
  }
  if (step === "shot_video") {
    for (const panel of project?.panels || []) {
      if (panel.still_url) choices.push({ token: `panel:${panel.id}`, label: `Shot image ${panel.order}`, url: panel.still_url });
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

function isPicture(asset) {
  if (!asset?.url) return false;
  if (isVideoUrl(asset.url) || isAudioUrl(asset.url)) return false;
  const type = asset.content_type || "";
  return !type.startsWith("video/") && !type.startsWith("audio/");
}

function StepFiles({ step, project, allowReferences, onRender, onUpload, onPreview, onDelete, onRead, busy }) {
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
            Tick several pictures to use them. Leave them unticked for text only. Cloud providers need a public URL or the job stays text only and says so.
          </p>
          {choices.length === 0 && <p className="text-[12px] text-mute">No pictures to use yet.</p>}
          {choices.map((choice) => (
            <label key={choice.token} className="mt-1 flex items-center gap-2 text-[12px]">
              <input type="checkbox" checked={selected.has(choice.token)} onChange={() => toggle(choice.token)} />
              <span className="truncate">{choice.label}</span>
            </label>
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
    if (selected && (step === "shot_image" || step === "shot_video") && shotPrompt !== (selected.prompt || "")) {
      await onPatchPanel(selected.id, { prompt: shotPrompt });
    }
  }

  async function run(job) {
    try {
      await saveDrafts();
      onJob(job.type, jobTarget(job, card, selected));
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
      await onCreatePanel(shotName.trim());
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
      <div className="border-b border-rule px-4 py-3">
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
                <p className="m-0 font-mono text-[10px] uppercase tracking-wide text-mute">{label} prompt</p>
                <input
                  value={cardName}
                  aria-label="Card name"
                  className={FIELD}
                  onChange={(event) => setCardName(event.target.value)}
                  onBlur={() => saveDrafts().catch(() => {})}
                />
                <Textarea
                  value={cardPrompt}
                  aria-label="Card prompt"
                  placeholder="Picture prompt for this card"
                  disabled={busy}
                  onChange={(event) => setCardPrompt(event.target.value)}
                  onBlur={() => saveDrafts().catch(() => {})}
                />
                <Button type="button" disabled={busy} onClick={() => onDeleteCard(card)}>
                  Delete this card
                </Button>
              </>
            ) : (
              <p className="text-[12px] text-mute">Select a card to write its prompt.</p>
            )}
          </div>
        )}
        {(step === "shot_image" || step === "shot_video") && (
          <div className="mt-3 space-y-1.5">
            <input
              value={shotName}
              onChange={(event) => setShotName(event.target.value)}
              placeholder="Shot name"
              aria-label="New shot name"
              className={FIELD}
            />
            <Button type="button" disabled={busy || !project || !shotName.trim()} onClick={addShot}>
              Add shot
            </Button>
            {selected && (
              <Textarea
                value={shotPrompt}
                aria-label="Shot prompt"
                placeholder="Picture prompt for this shot"
                disabled={busy}
                onChange={(event) => setShotPrompt(event.target.value)}
                onBlur={() => saveDrafts().catch(() => {})}
              />
            )}
          </div>
        )}
        <div className="mt-3 space-y-2">
          {(page.jobs || []).map((job) => (
            <div key={job.type}>
              <Button
                disabled={busy || !project || (job.needsShot && !selected)}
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
      </div>

      <div className="min-h-0 flex-1 overflow-auto px-4 py-3">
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

      <form className="border-t border-rule px-4 py-3" onSubmit={onSend}>
        <Textarea
          value={draft}
          onChange={(event) => onDraft(event.target.value)}
          placeholder={page.id === "story" ? "Write the story…" : `Ask for a change on ${page.label}…`}
          disabled={!project || busy}
        />
        <Button type="submit" variant="primary" className="mt-2" disabled={!project || busy || !draft.trim()}>
          {busy ? "Working…" : "Send"}
        </Button>
      </form>
    </div>
  );
}
