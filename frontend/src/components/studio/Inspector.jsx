import { EngineBar } from "./EngineBar.jsx";
import { StepPanel } from "./StepPanel.jsx";

export function Inspector(props) {
  return (
    <section className="flex h-full min-w-0 flex-col overflow-hidden border-l border-rule bg-panel">
      <EngineBar
        project={props.project}
        engines={props.engines}
        mode={props.mode}
        pins={props.pins}
        busy={props.busy}
        onMode={props.onMode}
        onSlot={props.onSlot}
      />
      <StepPanel
        step={props.step}
        project={props.project}
        selected={props.selected}
        busy={props.busy}
        error={props.error}
        draft={props.draft}
        pending={props.pending}
        onDraft={props.onDraft}
        onSend={props.onSend}
        onJob={props.onJob}
        onRender={props.onRender}
        onDuration={props.onDuration}
        onUpload={props.onUpload}
        onPreview={props.onPreview}
        card={props.card}
        onPatchCard={props.onPatchCard}
        onCreateCard={props.onCreateCard}
        onDeleteCard={props.onDeleteCard}
        onDeleteAsset={props.onDeleteAsset}
        onRead={props.onRead}
        onCreatePanel={props.onCreatePanel}
        onPatchPanel={props.onPatchPanel}
      />
    </section>
  );
}
