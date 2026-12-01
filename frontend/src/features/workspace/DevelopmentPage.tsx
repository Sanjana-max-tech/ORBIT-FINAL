import { useCallback, useEffect, useState } from "react";
import { orbitApi, type AgentExecution } from "../../api";
import { ConfirmationDialog, ErrorDisplay, FormField, StatusBadge } from "../../components/index";
import { useApi } from "../../hooks/useApi";
import { WorkspacePage } from "./WorkspacePage";

type CodeResult = { sdk?: string; model?: string; changes?: { path: string; content: string }[]; events?: unknown[] };

export function DevelopmentPage({ projectId }: { projectId: number }) {
  const [{ busy, error, clearError }, run] = useApi();
  const [task, setTask] = useState(() => sessionStorage.getItem(`coding-task-${projectId}`) || "");
  const [paths, setPaths] = useState(() => sessionStorage.getItem(`coding-files-${projectId}`) || "src/academic_rules.py, tests/test_academic_rules.py");
  const [model, setModel] = useState("");
  const [models, setModels] = useState<string[]>([]);
  const [runs, setRuns] = useState<AgentExecution[]>([]);
  const [reviewing, setReviewing] = useState<number | null>(null);
  const [workspaceRevision, setWorkspaceRevision] = useState(0);
  const load = useCallback(async () => {
    const rows = await run(() => orbitApi.codingRuns(projectId));
    if (rows) setRuns(rows);
  }, [projectId, run]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { void orbitApi.models().then(rows => setModels(rows.map(row => row.name))).catch(() => setModels([])); }, []);
  useEffect(() => { sessionStorage.setItem(`coding-task-${projectId}`, task); }, [projectId, task]);
  useEffect(() => { sessionStorage.setItem(`coding-files-${projectId}`, paths); }, [projectId, paths]);
  const running = runs.some(row => row.status === "queued" || row.status === "running");
  const pending = runs.some(row => row.status === "waiting_for_approval");
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void load(), 2000);
    return () => window.clearInterval(timer);
  }, [running, load]);

  const start = async (event: React.FormEvent) => {
    event.preventDefault();
    const files = paths.split(",").map(value => value.trim()).filter(Boolean);
    const result = await run(() => orbitApi.startCoding(projectId, task, files, model || undefined));
    if (result) await load();
  };
  const apply = async () => {
    if (!reviewing) return;
    const result = await run(() => orbitApi.applyCoding(projectId, reviewing));
    setReviewing(null);
    if (result) { setWorkspaceRevision(value => value + 1); await load(); }
  };

  return <div className="card-stack">
    <section className="card">
      <div className="card__header card__header--split">
        <h2 className="card__title">OpenHands code editor</h2>
        <button className="btn btn--secondary" onClick={() => void load()} disabled={busy}>Refresh coding runs</button>
      </div>
      <p>Generate code using the installed OpenHands SDK and your configured AI provider. The agent can read and edit only the files listed below. Review the proposed source before applying it.</p>
      <p>Approve the specification, architecture, and resource allocations first. Generation runs in staging; it cannot execute shell commands or access database records.</p>
      {error && <ErrorDisplay error={error} onDismiss={clearError} />}
      <form onSubmit={start}>
        <FormField label="Coding task" htmlFor="coding-task">
          <textarea id="coding-task" className="form-textarea" rows={6} value={task} onChange={e => setTask(e.target.value)} minLength={20} maxLength={12000} required placeholder="Describe the code change, function signatures, and expected behavior." />
        </FormField>
        <FormField label="Editable files (comma separated)" htmlFor="coding-paths">
          <input id="coding-paths" className="form-input" value={paths} onChange={e => setPaths(e.target.value)} required />
        </FormField>
        <FormField label="Local coding model" htmlFor="coding-model">
          <select id="coding-model" className="form-select" value={model} onChange={event => setModel(event.target.value)}><option value="">Use configured provider model</option>{models.map(name => <option key={name} value={name}>{name}</option>)}</select>
          <small>Choosing an installed local model keeps this coding run on your computer.</small>
        </FormField>
        <button className="btn btn--primary" disabled={busy || running || pending}>Generate code with OpenHands</button>
      </form>
    </section>
    {runs.map(row => {
      const result = row.result as CodeResult | undefined;
      return <section className="card" key={row.id}>
        <div className="card__header card__header--split"><h3>Coding run #{row.id}</h3><StatusBadge status={row.status} /></div>
        {result?.sdk && <p>{result.sdk} · {result.model} · {result.changes?.length ?? 0} changed files</p>}
        {row.failure_message && <p role="alert">{row.failure_message} ({row.failure_code})</p>}
        {row.failure_message && result?.events && <details><summary>Run diagnostics</summary><pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(result.events, null, 2)}</pre></details>}
        {result?.changes?.map(change => <details key={change.path}><summary>{change.path}</summary><pre style={{ maxHeight: 380, overflow: "auto", padding: 16, fontSize: 13 }}>{change.content}</pre></details>)}
        {row.status === "waiting_for_approval" && <button className="btn btn--primary" disabled={busy} onClick={() => setReviewing(row.id)}>Apply reviewed changes</button>}
        {["queued", "running", "waiting_for_approval"].includes(row.status) && <button className="btn btn--ghost" disabled={busy} onClick={async () => { await run(() => orbitApi.cancelAgent(projectId, row.id, "Cancelled from the development screen")); await load(); }}>Cancel coding run</button>}
      </section>;
    })}
    {reviewing && <ConfirmationDialog open title="Apply code changes?" description="The reviewed files will be saved in this project's workspace. Existing files must still match the version used by the agent." confirmLabel="Apply changes" busy={busy} onConfirm={() => void apply()} onCancel={() => setReviewing(null)} />}
    <WorkspacePage key={workspaceRevision} projectId={projectId} />
  </div>;
}
