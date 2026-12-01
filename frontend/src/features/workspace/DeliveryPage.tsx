import { useEffect, useState } from "react";
import { orbitApi, type DeliveryStatus } from "../../api";
import { Empty, ErrorDisplay } from "../../components/index";
import { useApi } from "../../hooks/useApi";

export function DeliveryPage({ projectId, mode }: { projectId: number; mode: "testing" | "deployment" }) {
  const [{ busy, error, clearError }, run] = useApi();
  const [state, setState] = useState<DeliveryStatus | null>(null);
  const refresh = async () => {
    const result = await run(() => orbitApi.deliveryStatus(projectId));
    if (result) setState(result);
  };
  useEffect(() => { void refresh(); }, [projectId]);
  const check = async () => {
    const result = await run(() => orbitApi.runProjectChecks(projectId));
    if (result) setState(result);
  };
  const preview = async (start: boolean) => {
    const result = await run(() => start ? orbitApi.startProjectPreview(projectId) : orbitApi.stopProjectPreview(projectId));
    if (result) setState(result);
  };
  const finish = async () => {
    const result = await run(() => orbitApi.finishProject(projectId));
    if (result) setState(result);
  };
  return <section className="card">
    <div className="card__header card__header--split"><h2 className="card__title">{mode === "testing" ? "Project checks" : "Local app preview"}</h2><button className="btn btn--secondary" onClick={() => void refresh()} disabled={busy}>Refresh delivery status</button></div>
    {error && <ErrorDisplay error={error} onDismiss={clearError} />}
    {!state ? <Empty>Loading project delivery status…</Empty> : !state.configured ? <Empty>This project has no local test and preview configuration. An administrator can register its workspace entry point.</Empty> : <>
      <p>Source revision <code>{state.source_revision}</code></p>
      {mode === "testing" ? <>
        <p>Run the project’s unit and API checks in an isolated test process. These checks use an in-memory database.</p>
        <button className="btn btn--primary" onClick={() => void check()} disabled={busy}>{busy ? "Running checks…" : "Run project checks"}</button>
        {state.checks && <div role="status"><p><strong>{state.checks.passed ? "Passed" : "Failed"}</strong> · {state.checks.count} tests · {state.checks.duration_seconds}s · {state.checks_current ? "Current source verified" : "Run again after source changes"}</p><details><summary>Check output</summary><pre style={{ maxHeight: 520, overflow: "auto", whiteSpace: "pre-wrap" }}>{state.checks.output}</pre></details></div>}
      </> : <>
        <p>Start the app on this computer after its current source passes project checks.</p>
        {!state.checks_current && <p>Open Testing and pass the checks for this source revision first.</p>}
        <p role="status">{state.preview?.running ? state.preview.current ? "The current app is running." : "An earlier source revision is running. Stop it and start the current app." : "The local app is stopped."}</p>
        <div className="page-actions"><button className="btn btn--primary" disabled={busy || !state.checks_current || Boolean(state.preview?.running)} onClick={() => void preview(true)}>Start local app</button><button className="btn btn--secondary" disabled={busy || !state.preview?.running} onClick={() => void preview(false)}>Stop local app</button>{state.preview?.running && <a className="btn btn--success" href={state.preview.url} target="_blank" rel="noreferrer">Open finished app</a>}</div>
        <p>After implementation tasks are reviewed, record the finished project.</p>
        <button className="btn btn--primary" disabled={busy || !state.checks_current || !state.preview?.current || state.project_status === "completed"} onClick={() => void finish()}>Finish project</button>
        {state.project_status === "completed" && <p role="status">Project completed. The verified app is ready to use.</p>}
      </>}
    </>}
  </section>;
}
