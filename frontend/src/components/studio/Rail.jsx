import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";

import { AssetBin } from "./AssetBin.jsx";

export function Rail({ projects, project, mode, busy, onCreate, onOpen, onUpload, onPreview }) {
  return (
    <aside className="flex h-full flex-col overflow-hidden border-r border-rule bg-rail px-3.5 py-4">
      <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-tungsten">anime-GenAI-studio</p>
      <p className="mb-4 mt-1 text-[13px] text-mute">Anime → live action</p>
      <Button variant="primary" width="full" onClick={onCreate} disabled={busy}>
        New project
      </Button>
      <p className="mb-0 mt-1 font-mono text-[10px] text-mute">New projects: {mode || "…"}</p>
      <ScrollArea className="mt-3 min-h-0 flex-1">
        <ul className="m-0 list-none p-0">
          {projects.map((p) => (
            <li key={p.id} className="mb-1.5">
              <Button
                width="full"
                variant={project?.id === p.id ? "active" : "default"}
                className="justify-between text-left"
                onClick={() => onOpen(p.id)}
              >
                <span className="truncate">{p.title}</span>
                <em className="font-mono text-[10px] not-italic text-mute">{p.status}</em>
              </Button>
            </li>
          ))}
        </ul>
      </ScrollArea>
      <Separator className="my-3" />
      <AssetBin project={project} onUpload={onUpload} onPreview={onPreview} />
    </aside>
  );
}
