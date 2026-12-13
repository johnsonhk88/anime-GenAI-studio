import { useRef, useState } from "react";

import { isAudioUrl, isVideoUrl } from "@/api.js";
import { Button } from "@/components/ui/button";

export function AssetBin({ project, onUpload, onPreview }) {
  const inputRef = useRef(null);
  const [failed, setFailed] = useState({});
  const assets = project?.assets || [];
  return (
    <div>
      <p className="mb-1 font-mono text-[11px] uppercase tracking-[0.12em] text-mute">Uploads</p>
      <p className="mb-2 text-[12px] text-mute">Stored in the object store, not on this computer's project folder.</p>
      <Button type="button" width="full" disabled={!project} onClick={() => inputRef.current?.click()}>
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
      <ul className="mt-3 list-none p-0">
        {assets.map((asset) => {
          const image = asset.url && !isVideoUrl(asset.url) && !isAudioUrl(asset.url);
          return (
            <li key={asset.id} className="mb-2">
              <button type="button" className="flex w-full items-center gap-2 text-left" onClick={() => onPreview(asset)}>
                {image && !failed[asset.id] ? (
                  <img
                    src={asset.url}
                    alt=""
                    className="h-12 w-16 bg-black object-cover"
                    onError={() => setFailed((current) => ({ ...current, [asset.id]: true }))}
                  />
                ) : (
                  <span className="grid h-12 w-16 place-items-center bg-black font-mono text-[9px] text-mute">
                    {failed[asset.id] ? "no preview" : asset.kind}
                  </span>
                )}
                <span className="min-w-0">
                  <em className="block truncate font-mono text-[10px] not-italic text-print">{asset.original_name || asset.kind}</em>
                  <em className="block truncate font-mono text-[9px] not-italic text-mute">{asset.object_uri || asset.storage_key}</em>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
