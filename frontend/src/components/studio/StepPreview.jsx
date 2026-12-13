import { useState } from "react";

import { isAudioUrl, isVideoUrl } from "@/api.js";
import { cn } from "@/lib/utils";

function Media({ src, alt }) {
  if (!src) return null;
  if (isVideoUrl(src)) return <video key={src} src={src} controls playsInline className="max-h-[48vh] max-w-full" />;
  if (isAudioUrl(src)) return <audio key={src} src={src} controls className="w-full max-w-md" />;
  return <img key={src} src={src} alt={alt || ""} className="max-h-[48vh] max-w-full" />;
}

function Empty({ children }) {
  return <p className="px-6 text-center text-sm text-mute">{children}</p>;
}

function VersionStrip({ versions, kind, onPreview, onUse }) {
  const rows = (versions || []).filter((version) => !kind || version.kind === kind);
  if (!rows.length) return null;
  return (
    <div className="mt-1 flex gap-1 overflow-auto">
      {rows.map((version, index) => (
        <div key={version.id || `${version.kind}-${version.path}`} className={version.current ? "border border-tungsten" : "border border-rule"}>
          <button
            type="button"
            title={`Preview version ${index + 1}`}
            onClick={() => onPreview?.({ url: version.url, original_name: `Version ${index + 1}`, object_uri: "" })}
          >
            {isVideoUrl(version.url) ? (
              <span className="grid h-10 w-14 place-items-center bg-black font-mono text-[9px] text-mute">video</span>
            ) : (
              <img src={version.url} alt="" className="h-10 w-14 object-cover" />
            )}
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

export function StepPreview({ step, project, selected, preview, cardKey, onSelectCard, onSelectVersion, onClearPreview, onPreview }) {
  const [failed, setFailed] = useState("");
  if (preview) {
    return (
      <div className="relative mx-4 grid min-h-[42vh] place-items-center border border-rule bg-black">
        <button type="button" className="absolute right-3 top-3 font-mono text-[10px] text-tungsten" onClick={onClearPreview}>
          Close preview
        </button>
        <div className="px-4 text-center">
          <Media src={preview.url} alt={preview.name} />
          {failed === preview.url && <Empty>Could not preview this file.</Empty>}
          <p className="mt-2 break-all font-mono text-[10px] text-mute">{preview.objectUri || preview.name}</p>
        </div>
      </div>
    );
  }

  if (!project) return <div className="mx-4 grid min-h-[42vh] place-items-center border border-rule bg-black"><Empty>Create a project, then start at Story.</Empty></div>;

  if (step === "story") {
    return (
      <div className="mx-4 grid min-h-[42vh] place-items-center border border-rule bg-black px-8">
        <p className="max-w-xl text-center text-sm text-print">{project.brief || "No story yet. Write it in the chat on this page."}</p>
      </div>
    );
  }

  if (step === "world") {
    const rows = [
      ...(project.characters || []).map((row) => ({ ...row, group: "Person", kind: "character" })),
      ...(project.scenes || []).map((row) => ({ ...row, group: "Place", kind: "scene" })),
      ...(project.objects || []).map((row) => ({ ...row, group: "Prop", kind: "object" })),
    ];
    return (
      <div className="mx-4 min-h-[42vh] border border-rule bg-black p-3">
        {rows.length === 0 && <Empty>No people, places, or props yet. Add one on this page, or read a picture.</Empty>}
        <ul className="grid list-none grid-cols-[repeat(auto-fill,minmax(140px,1fr))] gap-2 p-0">
          {rows.map((row) => {
            const key = `${row.kind}:${row.id}`;
            return (
              <li key={row.id} className={cn("p-1", key === cardKey ? "border border-tungsten" : "border border-rule")}>
                <button type="button" className="block w-full text-left" onClick={() => onSelectCard?.(key)}>
                  {row.image_url ? (
                    <img src={row.image_url} alt={row.name} className="aspect-video w-full object-cover" />
                  ) : (
                    <p className="grid aspect-video w-full place-items-center bg-stage text-center font-mono text-[10px] text-mute">No picture yet</p>
                  )}
                  <p className="mt-1 font-mono text-[10px] text-mute">{row.group}</p>
                  <p className="truncate text-xs">{row.name}</p>
                </button>
                <VersionStrip versions={row.versions} kind="image" onPreview={onPreview} onUse={onSelectVersion} />
              </li>
            );
          })}
        </ul>
      </div>
    );
  }

  if (step === "shot_image") {
    return (
      <div className="relative mx-4 grid min-h-[42vh] place-items-center border border-rule bg-black pb-16">
        {selected?.still_url ? (
          <img
            src={selected.still_url}
            alt={selected.caption || "shot image"}
            className="max-h-[48vh] max-w-full"
            onError={() => setFailed(selected.still_url)}
          />
        ) : (
          <Empty>No picture for this shot yet. Use Make this shot's picture.</Empty>
        )}
        {failed === selected?.still_url && <Empty>Could not preview this picture.</Empty>}
        <div className="absolute inset-x-3 bottom-3">
          <VersionStrip versions={selected?.versions} kind="still" onPreview={onPreview} onUse={onSelectVersion} />
        </div>
      </div>
    );
  }

  if (step === "shot_video") {
    const clip = selected?.clip_url && isVideoUrl(selected.clip_url) ? selected.clip_url : "";
    return (
      <div className="relative mx-4 grid min-h-[42vh] place-items-center border border-rule bg-black pb-16">
        {clip ? (
          <video key={clip} src={clip} controls playsInline className="max-h-[48vh] max-w-full" />
        ) : (
          <Empty>No video for this shot yet. The picture is on Shot image, not here.</Empty>
        )}
        <div className="absolute inset-x-3 bottom-3">
          <VersionStrip versions={selected?.versions} kind="clip" onPreview={onPreview} onUse={onSelectVersion} />
        </div>
      </div>
    );
  }

  if (step === "voice") {
    return (
      <div className="mx-4 min-h-[42vh] border border-rule bg-black p-4">
        {(project.vo_lines || []).length === 0 && <Empty>No spoken lines yet.</Empty>}
        {(project.vo_lines || []).map((line) => {
          const take = line.takes?.[line.takes.length - 1];
          return (
            <article key={line.id} className="border-t border-rule py-3">
              <p className="text-sm">Shot {line.panel_order} · {line.speaker}</p>
              <p className="text-[13px] text-mute">{line.text}</p>
              {take?.audio_url ? <audio controls src={take.audio_url} className="mt-2 w-full" /> : <p className="font-mono text-[10px] text-mute">No audio yet</p>}
            </article>
          );
        })}
      </div>
    );
  }

  if (step === "music") {
    const cue = project.music_cues?.[0];
    return (
      <div className="mx-4 grid min-h-[42vh] content-center border border-rule bg-black px-4">
        {!cue && <Empty>No music yet.</Empty>}
        {cue && (
          <>
            <p className="text-sm">{cue.name}</p>
            <p className="text-[13px] text-mute">{cue.mood_prompt}</p>
            {cue.audio_url ? <audio controls src={cue.audio_url} className="mt-3 w-full" /> : <Empty>No music file yet.</Empty>}
          </>
        )}
      </div>
    );
  }

  const mix = [...(project.jobs || [])].reverse().find((job) => job.type === "mix" && job.status === "done");
  const finalUrl = mix?.result?.mix?.final_url;
  return (
    <div className="mx-4 grid min-h-[42vh] place-items-center border border-rule bg-black">
      {finalUrl && isVideoUrl(finalUrl) ? (
        <video key={finalUrl} src={finalUrl} controls playsInline className="max-h-[48vh] max-w-full" />
      ) : (
        <Empty>No finished film yet. Combine the videos, voice, and music on this page.</Empty>
      )}
    </div>
  );
}

export function ShotPicker({ panels, selectedId, onSelect, mode }) {
  if (!panels.length) return <p className="px-4 py-2 text-sm text-mute">Shots appear after the story is written.</p>;
  return (
    <ol className="mx-4 mb-3 mt-3 flex list-none gap-2 overflow-auto p-0">
      {panels.map((panel) => {
        const thumb = mode === "video" && isVideoUrl(panel.clip_url) ? null : panel.still_url;
        return (
          <li key={panel.id}>
            <button
              type="button"
              onClick={() => onSelect(panel.id)}
              className={cn(
                "w-[132px] border p-1.5 text-left",
                panel.id === selectedId ? "border-tungsten" : "border-rule",
              )}
            >
              <span className="font-display text-base text-tungsten">#{String(panel.order).padStart(2, "0")}</span>
              {thumb ? (
                <img src={thumb} alt="" className="aspect-video w-full object-cover" />
              ) : (
                <i className="block aspect-video w-full bg-black" />
              )}
              <em className="block truncate font-sans text-[11px] not-italic text-mute">{panel.caption}</em>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
