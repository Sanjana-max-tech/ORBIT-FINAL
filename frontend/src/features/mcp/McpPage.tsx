import { FormEvent, useEffect, useState } from "react";
import { orbitApi, type MCPServer, type MCPTool } from "../../api";
import { useApi } from "../../hooks/useApi";
import { Empty, ErrorDisplay, FormField, Json, List, StatusBadge } from "../../components/index";

type Props = { projectId: number };

function McpRegisterForm({
  projectId,
  onRegistered,
}: {
  projectId: number;
  onRegistered: () => void;
}) {
  const [{ busy, error, clearError }, run] = useApi();
  const [transport, setTransport] = useState<"stdio" | "streamable_http">("stdio");

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const argsString = String(f.get("arguments") ?? "").trim();
    const argsList = argsString ? argsString.split(/\s+/).filter(Boolean) : [];

    const result = await run(() =>
      orbitApi.createMcpServer(projectId, {
        name: String(f.get("name")),
        transport,
        command: String(f.get("command") ?? "").trim() || undefined,
        endpoint: String(f.get("endpoint") ?? "").trim() || undefined,
        arguments: argsList,
      })
    );
    if (result) {
      (e.target as HTMLFormElement).reset();
      onRegistered();
    }
  };

  return (
    <form className="card mcp-register-card" onSubmit={submit}>
      <h3 className="card__title">Register MCP server</h3>
      <p className="card__subtitle">
        Connect external Model Context Protocol tooling via process STDIO or streaming HTTP SSE.
      </p>

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      <div className="form-row">
        <label htmlFor="mcp-name">Name</label>
        <input
          id="mcp-name"
          name="name"
          className="form-input"
          required
          placeholder="My MCP server"
        />
      </div>

      <div className="form-row">
        <label htmlFor="mcp-transport">Transport</label>
        <select
          id="mcp-transport"
          name="transport"
          className="form-select"
          value={transport}
          onChange={(e) => setTransport(e.target.value as "stdio" | "streamable_http")}
        >
          <option value="stdio">STDIO (Local Command Process)</option>
          <option value="streamable_http">Streamable HTTP (Remote Server)</option>
        </select>
      </div>

      {transport === "stdio" ? (
        <>
          <div className="form-row">
            <label htmlFor="mcp-command">Command</label>
            <input
              id="mcp-command"
              name="command"
              className="form-input"
              placeholder="npx my-mcp-server"
            />
          </div>
          <div className="form-row">
            <label htmlFor="mcp-args">Arguments (space separated)</label>
            <input
              id="mcp-args"
              name="arguments"
              className="form-input"
              placeholder="--stdio --port 3000"
            />
          </div>
        </>
      ) : (
        <div className="form-row">
          <label htmlFor="mcp-endpoint">HTTPS endpoint</label>
          <input
            id="mcp-endpoint"
            name="endpoint"
            className="form-input"
            placeholder="https://mcp.company.internal/sse"
          />
        </div>
      )}

      <button className="btn btn--primary" type="submit" disabled={busy}>
        {busy ? "Registering…" : "Register"}
      </button>
    </form>
  );
}

function ServerCard({
  server,
  projectId,
  onRefresh,
}: {
  server: MCPServer;
  projectId: number;
  onRefresh: () => void;
}) {
  const [{ busy, error, clearError }, run] = useApi();
  const [tools, setTools] = useState<MCPTool[] | null>(null);
  const [healthStatus, setHealthStatus] = useState<string | null>(null);
  const [invokingTool, setInvokingTool] = useState<MCPTool | null>(null);
  const [toolArgsJson, setToolArgsJson] = useState("{}");
  const [toolResult, setToolResult] = useState<any>(null);

  const discover = async () => {
    const result = await run(() => orbitApi.mcpTools(projectId, server.id));
    if (result !== undefined) setTools(result);
  };

  const checkHealth = async () => {
    setHealthStatus("Pinging…");
    try {
      const res = await orbitApi.mcpHealth(projectId, server.id);
      setHealthStatus(`Healthy: ${res.status || "OK"}`);
    } catch (e: any) {
      setHealthStatus(`Unhealthy: ${e.message || "Failed"}`);
    }
  };

  const toggleEnabled = async () => {
    await run(() => orbitApi.toggleMcpServer(projectId, server.id, !server.enabled));
    onRefresh();
  };

  const handleInvoke = async (e: FormEvent) => {
    e.preventDefault();
    if (!invokingTool) return;
    let parsed = {};
    try {
      parsed = JSON.parse(toolArgsJson);
    } catch {
      // default
    }
    const res = await run(() =>
      orbitApi.invokeMcpTool(projectId, server.id, invokingTool.name, parsed)
    );
    if (res) setToolResult(res);
  };

  return (
    <article className="card mcp-server-card">
      <div className="card__header card__header--split">
        <div className="mcp-server-card__title-row">
          <span className="card__code">{server.name}</span>
          <StatusBadge status={server.enabled ? "approved" : "rejected"} />
          <span className="badge badge--gray">{server.transport}</span>
        </div>
        {healthStatus && (
          <span className="badge badge--blue mono">{healthStatus}</span>
        )}
      </div>

      {server.command && (
        <p className="card__meta">
          Command: <code>{server.command} {server.arguments?.join(" ")}</code>
        </p>
      )}
      {server.endpoint && (
        <p className="card__meta">
          Endpoint: <code>{server.endpoint}</code>
        </p>
      )}

      {error && <ErrorDisplay error={error} onDismiss={clearError} />}

      <div className="card__actions">
        <button className="btn btn--secondary btn--sm" onClick={discover} disabled={busy}>
          {busy ? "Discovering…" : "Discover tools"}
        </button>
        <button className="btn btn--ghost btn--sm" onClick={checkHealth} disabled={busy}>
          Ping Health
        </button>
        <button className="btn btn--ghost btn--sm" onClick={toggleEnabled} disabled={busy}>
          {server.enabled ? "Disable Server" : "Enable Server"}
        </button>
      </div>

      {/* Discovered Tools */}
      {tools !== null && (
        <div className="mcp-tools">
          <strong>Discovered tools ({tools.length})</strong>
          {tools.length === 0 ? (
            <p className="card__meta">No tools found.</p>
          ) : (
            <ul className="mcp-tools__list">
              {tools.map((t) => (
                <li key={t.name} className="mcp-tools__item">
                  <div className="mcp-tools__item-header">
                    <code>{t.name}</code>
                    {t.description && <span> — {t.description}</span>}
                    <button
                      type="button"
                      className="btn btn--ghost btn--sm"
                      style={{ marginLeft: "auto" }}
                      onClick={() => {
                        setInvokingTool(t);
                        setToolResult(null);
                        setToolArgsJson(JSON.stringify(t.input_schema?.properties || {}, null, 2));
                      }}
                    >
                      Test Invoke
                    </button>
                  </div>
                  {t.input_schema && (
                    <details className="tool-schema-details">
                      <summary>Schema input definition</summary>
                      <pre className="json">{JSON.stringify(t.input_schema, null, 2)}</pre>
                    </details>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Tool Invocation Modal */}
      {invokingTool && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="dialog" aria-labelledby="invoke-tool-title">
            <h2 id="invoke-tool-title">Invoke Tool: {invokingTool.name}</h2>
            <p className="text-muted">{invokingTool.description}</p>
            <form onSubmit={handleInvoke}>
              <FormField label="JSON Arguments" htmlFor="tool-args-input">
                <textarea
                  id="tool-args-input"
                  className="form-textarea mono"
                  rows={4}
                  value={toolArgsJson}
                  onChange={(e) => setToolArgsJson(e.target.value)}
                  required
                />
              </FormField>

              {toolResult && (
                <div className="tool-result-box">
                  <span className="tool-result-box__title">Execution Result:</span>
                  <Json value={toolResult} />
                </div>
              )}

              <div className="confirm-dialog__actions">
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setInvokingTool(null)}
                >
                  Close
                </button>
                <button type="submit" className="btn btn--primary" disabled={busy}>
                  {busy ? "Running…" : "Execute Tool"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </article>
  );
}

export function McpPage({ projectId }: Props) {
  const [{ busy, error, clearError }, run] = useApi();
  const [servers, setServers] = useState<MCPServer[]>([]);

  const load = async () => {
    const data = await run(() => orbitApi.mcpServers(projectId));
    if (data) setServers(data);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  return (
    <div className="mcp-view">
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Model Context Protocol (MCP) Integrations</h2>
            <p className="card__subtitle">
              Securely expose external developer capabilities, filesystem operations, and third-party APIs to autonomous agents.
            </p>
          </div>
          <span className="badge badge--blue">{servers.length} Connected Servers</span>
        </div>
      </div>

      <div className="grid-2col">
        <McpRegisterForm projectId={projectId} onRegistered={load} />

        <div className="mcp-servers-list">
          {error && <ErrorDisplay error={error} onDismiss={clearError} />}
          {busy && servers.length === 0 ? (
            <Empty>Loading…</Empty>
          ) : servers.length === 0 ? (
            <Empty>No MCP servers registered for this project yet. Use the form to connect a server.</Empty>
          ) : (
            <List
              items={servers}
              render={(s: MCPServer) => (
                <ServerCard key={s.id} server={s} projectId={projectId} onRefresh={load} />
              )}
            />
          )}
        </div>
      </div>
    </div>
  );
}
