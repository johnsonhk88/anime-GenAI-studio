import { isVideoUrl } from "@/api.js";
import { ScrollArea } from "@/components/ui/scroll-area";

export function BibleGrid({ project }) {
  const groups = [
    ["Characters", project?.characters],
    ["Scenes", project?.scenes],
    ["Objects", project?.objects],
  ];
  return (
    <ScrollArea className="min-h-0 flex-1 px-4 pb-4">
      {groups.map(([label, rows]) => (
        <section key={label}>
          <h2 className="mb-2 mt-3 text-sm font-medium">{label}</h2>
          <ul className="mb-4 grid list-none grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-2.5 p-0">
            {(rows || []).map((r) => (
              <li key={r.id}>
                {r.image_url ? (
                  <img src={r.image_url} alt="" className="aspect-video w-full bg-black object-cover" />
                ) : (
                  <i className="aspect-video block w-full bg-black" />
                )}
                <strong className="text-sm font-medium">{r.name}</strong>
                <p className="mt-0.5 text-[13px] text-mute">{r.description}</p>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </ScrollArea>
  );
}

export function AudioBoard({ project }) {
  return (
    <ScrollArea className="min-h-0 flex-1 px-4 pb-4">
      {(project?.vo_lines || []).map((v) => {
        const take = v.takes?.[v.takes.length - 1];
        return (
          <article key={v.id} className="border-t border-rule py-3">
            <strong className="text-sm">
              P{v.panel_order} · {v.speaker}
            </strong>
            <p className="mt-0.5 text-[13px] text-mute">{v.text}</p>
            {take?.audio_url ? <audio controls src={take.audio_url} className="mt-2 w-full" /> : <small>No take yet</small>}
          </article>
        );
      })}
      {(project?.music_cues || []).map((c) => (
        <article key={c.id} className="border-t border-rule py-3">
          <strong className="text-sm">{c.name}</strong>
          <p className="mt-0.5 text-[13px] text-mute">{c.mood_prompt}</p>
          {c.audio_url ? <audio controls src={c.audio_url} className="mt-2 w-full" /> : <small>No bed yet</small>}
        </article>
      ))}
    </ScrollArea>
  );
}

export function MixBoard({ project }) {
  const job = [...(project?.jobs || [])].reverse().find((j) => j.type === "mix");
  if (!job) return <p className="px-4 py-2 text-sm text-mute">Run Mix to assemble picture, VO, and BGM.</p>;
  const mix = job.result?.mix || {};
  return (
    <ScrollArea className="min-h-0 flex-1 px-4 pb-4">
      <p className="text-sm">
        Last mix · <b>{job.status}</b>
      </p>
      {mix.final_url && isVideoUrl(mix.final_url) && (
        <video src={mix.final_url} controls playsInline className="mt-2 max-h-64 max-w-full" />
      )}
      <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-mute">{JSON.stringify(mix, null, 2)}</pre>
    </ScrollArea>
  );
}
