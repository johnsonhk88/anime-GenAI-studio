import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { stepById } from "@/lib/pipeline.js";

const FIELD = "w-full rounded-sm border border-rule bg-stage px-1.5 py-1 font-mono text-[10px] text-print outline-none focus:border-tungsten";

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
}) {
  const page = stepById(step);
  const end = useRef(null);
  const messages = (project?.messages || []).filter((message) => (message.step || "story") === step);
  const render = project?.render || {};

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
        <div className="mt-3 space-y-2">
          {(page.jobs || []).map((job) => (
            <div key={job.type}>
              <Button
                disabled={busy || !project || (job.needsShot && !selected)}
                onClick={() => onJob(job.type, job.needsShot ? selected?.id : "")}
              >
                {job.label}
              </Button>
              <p className="mb-0 mt-1 text-[12px] text-mute">{job.help}</p>
            </div>
          ))}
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
