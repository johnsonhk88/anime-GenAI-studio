import { useEffect, useRef, useState } from "react";

import { api, jobsPending } from "./api.js";
import { AudioBoard, BibleGrid, MixBoard } from "./components/studio/Boards.jsx";
import { Inspector } from "./components/studio/Inspector.jsx";
import { Pipeline } from "./components/studio/Pipeline.jsx";
import { PreviewStage } from "./components/studio/PreviewStage.jsx";
import { Rail } from "./components/studio/Rail.jsx";
import { ShotStrip } from "./components/studio/ShotStrip.jsx";
import { Button } from "./components/ui/button.jsx";
import { kindForFile, pipelineState, VIEWS } from "./lib/pipeline.js";

export default function App() {
  const [projects, setProjects] = useState([]);
  const [project, setProject] = useState(null);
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
    setSelectedId(loaded.panels?.[0]?.id || "");
    followJobs(id, loaded).catch((e) => setError(e.message));
  }

  useEffect(() => {
    refreshList().catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!selectedId && panels[0]) setSelectedId(panels[0].id);
  }, [panels, selectedId]);

  async function onCreate() {
    pollRef.current += 1;
    setBusy(true);
    setError("");
    try {
      const created = await api.createProject({ title: "New short", mode: "hybrid" });
      await refreshList();
      setProject(created);
      setSelectedId("");
      setDraft("Dark-fantasy 30s short: scarred swordsman vs temple spirit, rain, 16:9.");
      setView("board");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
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
        busy={busy}
        onCreate={onCreate}
        onOpen={openProject}
        onUpload={onUpload}
      />

      <section className="flex min-w-0 flex-col bg-stage">
        <header className="flex items-end justify-between gap-4 px-4 pb-1.5 pt-3.5">
          <div>
            <h1 className="m-0 text-[1.35rem] font-medium">{project ? project.title : "No project open"}</h1>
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
        busy={busy}
        error={error}
        draft={draft}
        onDraft={setDraft}
        onSend={onSend}
        onJob={runJob}
      />
    </div>
  );
}
