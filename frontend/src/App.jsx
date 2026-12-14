import { useEffect, useRef, useState } from "react";

import { api, jobsPending } from "./api.js";
import { Inspector } from "./components/studio/Inspector.jsx";
import { Rail } from "./components/studio/Rail.jsx";
import { ShotPicker, StepPreview } from "./components/studio/StepPreview.jsx";
import { Button } from "./components/ui/button.jsx";
import { EMPTY_PINS, findCard, kindForFile, nextHint, pinsFromEngine, SLOT_FIELDS, STEPS, stepDone } from "./lib/pipeline.js";

function ProjectTitle({ project, onRename }) {
  const [text, setText] = useState(project?.title || "");

  useEffect(() => {
    setText(project?.title || "");
  }, [project?.id, project?.title]);

  if (!project) {
    return <h1 className="m-0 text-[1.35rem] font-medium">No project open</h1>;
  }

  function commit() {
    const next = text.trim();
    if (!next || next === project.title) {
      setText(project.title);
      return;
    }
    onRename(next);
  }

  return (
    <input
      value={text}
      aria-label="Project title"
      onChange={(event) => setText(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === "Enter") event.currentTarget.blur();
        if (event.key === "Escape") {
          setText(project.title);
          event.currentTarget.blur();
        }
      }}
      title="Rename project"
      className="m-0 w-full min-w-0 border-0 border-b border-rule bg-transparent p-0 text-[1.35rem] font-medium text-print outline-none focus:border-tungsten"
    />
  );
}

export default function App() {
  const [projects, setProjects] = useState([]);
  const [project, setProject] = useState(null);
  const [engines, setEngines] = useState(null);
  const [mode, setMode] = useState("");
  const [pins, setPins] = useState(EMPTY_PINS);
  const [step, setStep] = useState("story");
  const [drafts, setDrafts] = useState({});
  const [pending, setPending] = useState("");
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [cardKey, setCardKey] = useState("");
  const pollRef = useRef(0);

  const panels = project?.panels || [];
  const selected = panels.find((p) => p.id === selectedId) || panels[0] || null;
  const card = findCard(project, cardKey);
  const done = stepDone(project);
  const draft = drafts[step] || "";

  async function followJobs(id, snapshot) {
    const token = ++pollRef.current;
    let next = snapshot;
    setProject(next);
    while (jobsPending(next)) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      if (token !== pollRef.current) return;
      next = await api.getProject(id);
      if (token !== pollRef.current) return;
      setProject(next);
    }
  }

  async function refreshList() {
    setProjects(await api.listProjects());
  }

  async function openProject(id) {
    pollRef.current += 1;
    const loaded = await api.getProject(id);
    setProject(loaded);
    setMode(loaded.mode || "hybrid");
    setPins(pinsFromEngine(loaded.engine));
    setSelectedId(loaded.panels?.[0]?.id || "");
    setCardKey("");
    followJobs(id, loaded).catch((e) => setError(e.message));
  }

  useEffect(() => {
    refreshList().catch((e) => setError(e.message));
    api
      .engines()
      .then((data) => {
        setEngines(data);
        setMode((current) => current || data.default_mode || "hybrid");
      })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!selectedId && panels[0]) setSelectedId(panels[0].id);
  }, [panels, selectedId]);

  useEffect(() => {
    if (step !== "world" || cardKey || !project) return;
    const first = project.characters?.[0]
      ? ["character", project.characters[0]]
      : project.scenes?.[0]
        ? ["scene", project.scenes[0]]
        : project.objects?.[0]
          ? ["object", project.objects[0]]
          : null;
    if (first) setCardKey(`${first[0]}:${first[1].id}`);
  }, [step, cardKey, project]);

  async function onCreate() {
    pollRef.current += 1;
    setBusy(true);
    setError("");
    try {
      const chosenMode = mode || engines?.default_mode || "hybrid";
      const body = { title: "New short", mode: chosenMode };
      for (const [field, value] of Object.entries(pins)) {
        if (value) body[field] = value;
      }
      const created = await api.createProject(body);
      await refreshList();
      setProject(created);
      setMode(created.mode || "hybrid");
      setPins(pinsFromEngine(created.engine));
      setSelectedId("");
      setCardKey("");
      setDrafts((current) => ({ ...current, story: "Dark-fantasy 30s short: scarred swordsman vs temple spirit, rain, 16:9." }));
      setStep("story");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function patchProject(body) {
    if (!project) return;
    setBusy(true);
    setError("");
    try {
      const updated = await api.patchProject(project.id, body);
      setProject(updated);
      setMode(updated.mode || "hybrid");
      setPins(pinsFromEngine(updated.engine));
      await refreshList();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function onRename(title) {
    if (project) patchProject({ title });
  }

  function onMode(next) {
    setMode(next);
    setPins(EMPTY_PINS);
    if (project) patchProject({ mode: next });
  }

  function onSlot(kind, patch) {
    const fields = SLOT_FIELDS[kind];
    if (!fields) return;
    const body = {};
    if (patch.profile !== undefined) body[fields[0]] = patch.profile;
    if (patch.model !== undefined) body[fields[1]] = patch.model;
    setPins((current) => ({ ...current, ...body }));
    if (project) patchProject(body);
  }

  function onDraft(value) {
    setDrafts((current) => ({ ...current, [step]: value }));
  }

  async function onSend(event) {
    event?.preventDefault?.();
    if (!project || !draft.trim()) return;
    const content = draft.trim();
    setPending(content);
    onDraft("");
    setBusy(true);
    setError("");
    try {
      const result = await api.chat(project.id, content, step);
      setPending("");
      await refreshList();
      followJobs(project.id, result.project).catch((err) => setError(err.message));
    } catch (err) {
      setPending("");
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function onRender(patch) {
    if (!project) return;
    patchProject({ render: { ...(project.render || {}), ...patch } });
  }

  function onDuration(duration) {
    if (!project || !selected || Number.isNaN(duration)) return;
    setBusy(true);
    api
      .patchPanel(project.id, selected.id, { duration })
      .then(setProject)
      .catch((err) => setError(err.message))
      .finally(() => setBusy(false));
  }

  function onPreview(asset) {
    setPreview({
      url: asset.url,
      name: asset.original_name || asset.kind || asset.name,
      objectUri: asset.object_uri || asset.storage_key || "",
      versionId: asset.versionId || "",
      current: Boolean(asset.current),
      versions: asset.versions || [],
    });
  }

  async function runJob(type, targetId = "") {
    if (!project) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.job(project.id, type, targetId);
      followJobs(project.id, result.project).catch((err) => setError(err.message));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteProject() {
    if (!project) return;
    if (!window.confirm(`Delete project “${project.title}”? This removes its pictures and files.`)) return;
    setBusy(true);
    setError("");
    try {
      await api.deleteProject(project.id);
      pollRef.current += 1;
      setProject(null);
      setSelectedId("");
      setCardKey("");
      setPreview(null);
      await refreshList();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function onPatchCard(kind, id, body) {
    try {
      const updated = await api.patchCard(project.id, kind, id, body);
      setProject(updated);
      return updated;
    } catch (err) {
      setError(err.message);
      throw err;
    }
  }

  async function onCreateCard(kind, name) {
    setBusy(true);
    setError("");
    try {
      const result = await api.createCard(project.id, { kind, name });
      setProject(result.project);
      setCardKey(`${result.kind}:${result.id}`);
      setStep("world");
    } catch (err) {
      setError(err.message);
      throw err;
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteCard(item) {
    if (!project || !item) return;
    if (!window.confirm(`Delete ${item.name}?`)) return;
    setBusy(true);
    setError("");
    try {
      setProject(await api.deleteCard(project.id, item.kind, item.id));
      setCardKey("");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function onCreatePanel(caption, prompt = "") {
    setBusy(true);
    setError("");
    try {
      const updated = await api.createPanel(project.id, { caption, prompt, duration: 5 });
      setProject(updated);
      const created = [...(updated.panels || [])].sort((a, b) => b.order - a.order)[0];
      if (created) setSelectedId(created.id);
      return created;
    } catch (err) {
      setError(err.message);
      throw err;
    } finally {
      setBusy(false);
    }
  }

  async function onPatchPanel(panelId, body) {
    try {
      const updated = await api.patchPanel(project.id, panelId, body);
      setProject(updated);
      return updated;
    } catch (err) {
      setError(err.message);
      throw err;
    }
  }

  async function onSelectVersion(versionId) {
    if (!project || !versionId) return;
    setBusy(true);
    setError("");
    try {
      setProject(await api.selectVersion(project.id, versionId));
      setPreview(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteAsset(assetId) {
    if (!project) return;
    if (!window.confirm("Delete this upload?")) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.deleteAsset(project.id, assetId);
      setProject(result.project);
      setPreview(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function onRead(assetId, prompt) {
    if (!project) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.readAsset(project.id, assetId, { prompt, step });
      setProject(result.project);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function onUpload(file) {
    if (!project || !file) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.uploadAsset(project.id, file, kindForFile(file), step);
      setProject(result.project);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid h-full min-h-0 grid-cols-[220px_minmax(0,1fr)_minmax(300px,380px)] overflow-hidden bg-stage text-print max-[1100px]:grid-cols-1 max-[1100px]:grid-rows-[auto_minmax(0,1fr)_minmax(0,42vh)] max-[1100px]:overflow-auto">
      <Rail
        projects={projects}
        project={project}
        mode={project ? project.mode : mode}
        busy={busy}
        onCreate={onCreate}
        onOpen={openProject}
        onDelete={onDeleteProject}
      />

      <section className="flex min-h-0 min-w-0 flex-col overflow-hidden bg-stage">
        <header className="flex items-end justify-between gap-4 px-4 pb-1.5 pt-3.5">
          <div>
            <ProjectTitle project={project} onRename={onRename} />
            {project && (
              <p className="mt-0.5 font-mono text-xs text-mute">
                {project.mode} · {project.status}
              </p>
            )}
          </div>
          <p className="mb-0 max-w-md text-right font-mono text-[10px] text-mute">{project ? nextHint(project) : "Start at Story."}</p>
        </header>
        <nav className="flex gap-1 overflow-auto px-4 pb-2">
          {STEPS.map((item) => (
            <Button key={item.id} variant={step === item.id ? "active" : "default"} onClick={() => setStep(item.id)}>
              {done[item.id] ? "● " : ""}
              {item.label}
            </Button>
          ))}
        </nav>
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <StepPreview
          step={step}
          project={project}
          selected={selected}
          preview={preview}
          cardKey={cardKey}
          onSelectCard={setCardKey}
          onSelectVersion={onSelectVersion}
          onClearPreview={() => setPreview(null)}
          onPreview={onPreview}
        />
        </div>
        {(step === "shot_image" || step === "shot_video") && (
          <ShotPicker
            panels={panels}
            selectedId={selected?.id}
            onSelect={setSelectedId}
            mode={step === "shot_video" ? "video" : "image"}
          />
        )}
      </section>

      <Inspector
        project={project}
        selected={selected}
        engines={engines}
        mode={mode}
        pins={pins}
        busy={busy}
        error={error}
        step={step}
        draft={draft}
        pending={pending}
        onDraft={onDraft}
        onSend={onSend}
        onJob={runJob}
        onRender={onRender}
        onDuration={onDuration}
        onUpload={onUpload}
        onPreview={onPreview}
        onSelectVersion={onSelectVersion}
        card={card}
        onPatchCard={onPatchCard}
        onCreateCard={onCreateCard}
        onDeleteCard={onDeleteCard}
        onDeleteAsset={onDeleteAsset}
        onRead={onRead}
        onCreatePanel={onCreatePanel}
        onPatchPanel={onPatchPanel}
        onMode={onMode}
        onSlot={onSlot}
      />
    </div>
  );
}
