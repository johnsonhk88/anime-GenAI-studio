import { useEffect, useRef, useState } from "react";

import { api, jobsPending } from "./api.js";
import { AudioBoard, BibleGrid, MixBoard } from "./components/studio/Boards.jsx";
import { Inspector } from "./components/studio/Inspector.jsx";
import { Pipeline } from "./components/studio/Pipeline.jsx";
import { PreviewStage } from "./components/studio/PreviewStage.jsx";
import { Rail } from "./components/studio/Rail.jsx";
import { ShotStrip } from "./components/studio/ShotStrip.jsx";
import { Button } from "./components/ui/button.jsx";
import { EMPTY_PINS, kindForFile, pinsFromEngine, pipelineState, SLOT_FIELDS, VIEWS } from "./lib/pipeline.js";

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
  const [view, setView] = useState("board");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const pollRef = useRef(0);

  const panels = project?.panels || [];
  const selected = panels.find((p) => p.id === selectedId) || panels[0] || null;
  const steps = pipelineState(project);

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
      setDraft("Dark-fantasy 30s short: scarred swordsman vs temple spirit, rain, 16:9.");
      setView("board");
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

  async function onSend(e) {
    e?.preventDefault?.();
    if (!project || !draft.trim()) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.chat(project.id, draft.trim());
      setDraft("");
      await refreshList();
      followJobs(project.id, result.project).catch((err) => setError(err.message));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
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

  async function onUpload(file) {
    if (!project || !file) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.uploadAsset(project.id, file, kindForFile(file));
      setProject(result.project);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid h-full grid-cols-[240px_minmax(0,1fr)_340px] bg-stage text-print max-[1100px]:grid-cols-1 max-[1100px]:grid-rows-[auto_1fr_auto]">
      <Rail
        projects={projects}
        project={project}
        mode={project ? project.mode : mode}
        busy={busy}
        onCreate={onCreate}
        onOpen={openProject}
        onUpload={onUpload}
      />

      <section className="flex min-w-0 flex-col bg-stage">
        <header className="flex items-end justify-between gap-4 px-4 pb-1.5 pt-3.5">
          <div>
            <ProjectTitle project={project} onRename={onRename} />
            {project && (
              <p className="mt-0.5 font-mono text-xs text-mute">
                {project.mode} · {project.status}
              </p>
            )}
          </div>
          <nav className="flex gap-1.5">
            {VIEWS.map((v) => (
              <Button key={v} variant={view === v ? "active" : "default"} onClick={() => setView(v)}>
                {v}
              </Button>
            ))}
          </nav>
        </header>
        <Pipeline steps={steps} />
        <PreviewStage project={project} view={view} selected={selected} busy={busy} onUpload={onUpload} />
        {view === "board" && <ShotStrip panels={panels} selectedId={selected?.id} onSelect={setSelectedId} />}
        {view === "bible" && <BibleGrid project={project} />}
        {view === "audio" && <AudioBoard project={project} />}
        {view === "mix" && <MixBoard project={project} />}
      </section>

      <Inspector
        project={project}
        selected={selected}
        engines={engines}
        mode={mode}
        pins={pins}
        busy={busy}
        error={error}
        draft={draft}
        onDraft={setDraft}
        onSend={onSend}
        onJob={runJob}
        onMode={onMode}
        onSlot={onSlot}
      />
    </div>
  );
}
