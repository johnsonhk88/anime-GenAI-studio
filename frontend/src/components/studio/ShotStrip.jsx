import { Button } from "@/components/ui/button";

export function ShotStrip({ panels, selectedId, onSelect }) {
  if (!panels.length) {
    return <p className="px-4 py-2 text-sm text-mute">Storyboard fills after the first brief.</p>;
  }
  return (
    <ol className="mx-4 mb-3 mt-3 flex list-none gap-2 overflow-auto p-0 pb-2">
      {panels.map((p) => (
        <li key={p.id}>
          <Button
            variant={p.id === selectedId ? "active" : "default"}
            className="w-[132px] flex-col items-stretch gap-1 p-1.5 text-left"
            onClick={() => onSelect(p.id)}
          >
            <span className="font-display text-base text-tungsten">#{String(p.order).padStart(2, "0")}</span>
            {p.still_url ? (
              <img src={p.still_url} alt="" className="aspect-video w-full bg-black object-cover" />
            ) : (
              <i className="aspect-video block w-full bg-black" />
            )}
            <em className="truncate font-sans text-[11px] not-italic text-mute">{p.caption}</em>
          </Button>
        </li>
      ))}
    </ol>
  );
}
