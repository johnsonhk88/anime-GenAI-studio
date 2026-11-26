import { useRef } from "react";

import { isAudioUrl, isVideoUrl } from "@/api.js";
import { Button } from "@/components/ui/button";

export function AssetBin({ project, onUpload }) {
  const inputRef = useRef(null);
  const assets = project?.assets || [];
  return (
    <div>
      <p className="mb-2 font-mono text-[11px] uppercase tracking-[0.12em] text-mute">Assets</p>
      <Button type="button" width="full" disabled={!project} onClick={() => inputRef.current?.click()}>
        Upload ref
      </Button>
      <input
        ref={inputRef}
        type="file"
        hidden
        accept="image/*,video/*,audio/*"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onUpload(file);
          e.target.value = "";
        }}
      />
      <ul className="mt-3 list-none p-0">
        {assets.map((a) => (
          <li key={a.id} className="mb-2 flex items-center gap-2 text-xs">
            {a.url && !isVideoUrl(a.url) && !isAudioUrl(a.url) ? (
              <img src={a.url} alt="" className="h-6 w-9 bg-black object-cover" />
            ) : (
              <span className="text-mute">{a.kind}</span>
            )}
            <em className="truncate font-mono text-[10px] not-italic text-mute">{a.original_name || a.kind}</em>
          </li>
        ))}
      </ul>
    </div>
  );
}
