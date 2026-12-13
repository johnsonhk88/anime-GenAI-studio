import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

import { EngineBar } from "./EngineBar.jsx";

const ASSET_JOB_TYPES = new Set([
  "regen_panel_still",
  "regen_panel_clip",
  "regen_character_still",
  "regen_scene_still",
  "regen_object_still",
  "regen_vo_audio",
]);

function jobMeta(job) {
  const result = job?.result || {};
  const rows = result.stills || result.clips || result.takes || [];
  const first = rows[0] || {};
  return {
    provider: first.provider || "",
    model: first.model || "",
    error: first.error || job?.error || "",
  };
}

export function Inspector({
  project,
  selected,
  engines,
  mode,
  pins,
  busy,
  error,
  draft,
  onDraft,
  onSend,
  onJob,
  onMode,
  onSlot,
}) {
  const lastJob = [...(project?.jobs || [])].reverse().find((job) => ASSET_JOB_TYPES.has(job.type));
  const meta = lastJob ? jobMeta(lastJob) : null;

  return (
    <section className="flex h-full min-w-0 flex-col overflow-auto border-l border-rule bg-panel">
      <EngineBar
        project={project}
        engines={engines}
        mode={mode}
        pins={pins}
        busy={busy}
        onMode={onMode}
        onSlot={onSlot}
      />
      <div className="px-4 pt-4">
        <p className="mb-2 font-mono text-[11px] uppercase tracking-[0.12em] text-mute">Shot</p>
        {!project && <p className="text-sm text-mute">Inspector fills when a project is open.</p>}
        {project && selected && (
          <>
            <h2 className="m-0 text-sm font-medium">{selected.caption || `Shot ${selected.order}`}</h2>
            <p className="mt-1 font-mono text-xs text-mute">
              {selected.camera} · {selected.duration}s · {selected.scene}
            </p>
            <p className="mt-1 text-[13px] text-mute">{selected.prompt}</p>
          </>
        )}
        {project && !selected && <p className="text-sm text-mute">No shots yet.</p>}
        <div className="mt-3 flex flex-wrap gap-1.5">
          <Button disabled={busy || !selected} onClick={() => onJob("regen_panel_still", selected?.id)}>
            Generate still
          </Button>
          <Button disabled={busy || !selected} onClick={() => onJob("regen_panel_clip", selected?.id)}>
            Generate clip
          </Button>
          <Button disabled={busy} onClick={() => onJob("regen_character_still")}>
            Character stills
          </Button>
          <Button disabled={busy} onClick={() => onJob("regen_scene_still")}>
            Scene stills
          </Button>
          <Button disabled={busy} onClick={() => onJob("regen_object_still")}>
            Object stills
          </Button>
          <Button disabled={busy} onClick={() => onJob("regen_vo_audio")}>
            Regen VO
          </Button>
          <Button disabled={busy} onClick={() => onJob("regen_bgm")}>
            Regen BGM
          </Button>
          <Button disabled={busy} onClick={() => onJob("mix")}>
            Mix
          </Button>
        </div>
        {lastJob && (
          <p className="mb-0 mt-2 break-words font-mono text-[10px] text-mute">
            {lastJob.type} · {lastJob.status}
            {meta.provider ? ` · ${meta.provider}` : ""}
            {meta.model ? ` · ${meta.model}` : ""}
          </p>
        )}
        {lastJob && meta.error && (
          <p className="mb-0 mt-1 break-words font-mono text-[10px] text-danger">{meta.error}</p>
        )}
      </div>
      <form className="mt-auto border-t border-rule px-4 pb-2 pt-3" onSubmit={onSend}>
        <p className="mb-2 font-mono text-[11px] uppercase tracking-[0.12em] text-mute">Director</p>
        <Textarea
          value={draft}
          onChange={(e) => onDraft(e.target.value)}
          placeholder="Brief the short, or rewrite VO, regen BGM, add a scene, mix…"
          disabled={!project || busy}
        />
        <div className="mt-2 flex items-center gap-3">
          <Button type="submit" variant="primary" disabled={!project || busy}>
            {busy ? "Working…" : "Send"}
          </Button>
          {error && <small className="font-mono text-xs text-danger">{error}</small>}
        </div>
      </form>
      {project && (project.jobs || []).length > 0 && (
        <div className="flex flex-wrap gap-1.5 px-4 pb-4 pt-2">
          {[...(project.jobs || [])]
            .slice(-6)
            .reverse()
            .map((j) => (
              <Badge key={j.id} variant={j.status} title={j.error || j.type}>
                {j.type} · {j.status}
              </Badge>
            ))}
        </div>
      )}
    </section>
  );
}
