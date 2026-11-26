import { useMemo, useState } from "react";

import { isAudioUrl, isVideoUrl } from "@/api.js";
import { cn } from "@/lib/utils";

export function PreviewStage({ project, view, selected, busy, onUpload }) {
  const mix = useMemo(() => {
    const jobs = (project?.jobs || []).filter((j) => j.type === "mix" && j.status === "done");
    return jobs.at(-1)?.result?.mix;
  }, [project]);
  const src =
    view === "mix"
      ? mix?.final_url || selected?.clip_url || selected?.still_url
      : selected?.clip_url || selected?.still_url;
  const [over, setOver] = useState(false);

  function drop(e) {
    e.preventDefault();
    setOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) onUpload(file);
  }

  return (
    <div
      className={cn(
        "relative mx-4 grid min-h-[42vh] place-items-center border border-rule bg-black",
        over && "border-tungsten",
      )}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      {!project && <p className="text-sm text-mute">Create a project, then brief the film in Director.</p>}
      {project && !src && (
        <p className="text-sm text-mute">{busy ? "Generating…" : "Drop a reference still or generate this shot."}</p>
      )}
      {src && isVideoUrl(src) && <video key={src} src={src} controls playsInline className="max-h-[48vh] max-w-full" />}
      {src && !isVideoUrl(src) && !isAudioUrl(src) && (
        <img key={src} src={src} alt={selected?.caption || "shot"} className="max-h-[48vh] max-w-full" />
      )}
      {selected && (
        <div className="absolute bottom-2 left-3 flex items-baseline gap-2.5 text-[13px] text-print [text-shadow:0_1px_8px_#000]">
          <span className="font-display text-lg tracking-wide text-tungsten">
            #{String(selected.order).padStart(2, "0")}
          </span>
          <span>
            {selected.caption} · {selected.duration}s
          </span>
        </div>
      )}
    </div>
  );
}
