import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { AIExecutionTrace, Project } from "../../api";
import { Empty } from "../../components/index";
import { recordedTime } from "./DashboardPanels";

const portfolioColors = ["#c6a675", "#8d7858", "#75918d", "#8ea7bd", "#a191a8", "#77787c"];
const tooltipStyle = { background: "var(--orbit-surface-raised)", border: "1px solid var(--orbit-border)", color: "var(--orbit-text)" };
const axisStyle = { fill: "var(--orbit-text-muted)", fontSize: 11 };

function PortfolioChart({ projects }: { projects: Project[] }) {
  const statusCounts = new Map<string, number>();
  projects.forEach((project) => {
    const status = (project.status || "Unknown").replaceAll("_", " ");
    const label = status.charAt(0).toUpperCase() + status.slice(1);
    statusCounts.set(label, (statusCounts.get(label) ?? 0) + 1);
  });
  const distribution = [...statusCounts].sort((left, right) => right[1] - left[1])
    .map(([name, count], index) => ({ name, count, fill: portfolioColors[index % portfolioColors.length] }));

  return (
    <section className="obsidian-panel" aria-labelledby="obsidian-observatory-title">
      <div className="obsidian-panel__header">
        <div><h3 id="obsidian-observatory-title">Project Observatory</h3><p>Recorded project status</p></div>
      </div>
      {distribution.length === 0 ? <Empty>No projects to chart.</Empty> : (
        <div className="obsidian-observatory">
          <div className="obsidian-observatory__chart" role="img" aria-label={`Project status distribution across ${projects.length} projects`}>
            <ResponsiveContainer width="100%" height={148}>
              <PieChart accessibilityLayer={false}>
                <Pie data={distribution} dataKey="count" nameKey="name" innerRadius="66%" outerRadius="90%"
                  startAngle={90} endAngle={-270} paddingAngle={distribution.length > 1 ? 3 : 0}
                  stroke="none" isAnimationActive={false} />
              </PieChart>
            </ResponsiveContainer>
            <div className="obsidian-observatory__count"><strong>{projects.length}</strong><small>Projects</small></div>
          </div>
          <ul className="obsidian-chart-legend" aria-label="Projects by recorded status">
            {distribution.map((item) => <li key={item.name}>
              <span aria-hidden="true" style={{ background: item.fill }} /><span>{item.name}</span><strong>{item.count}</strong>
            </li>)}
          </ul>
        </div>
      )}
    </section>
  );
}

function ExecutionChart({ traces, projectName }: { traces?: AIExecutionTrace[]; projectName?: string }) {
  const [days, setDays] = useState(30);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const interval = days === 7 ? 1 : days === 30 ? 5 : 15;
  const start = new Date(today);
  start.setDate(today.getDate() - days + 1);
  const end = new Date(today);
  end.setDate(today.getDate() + 1);
  const recent = (traces ?? []).map((trace) => ({ trace, time: recordedTime(trace.started_at) }))
    .filter(({ time }) => time >= start.getTime() && time < end.getTime());
  const ticks = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });
  const bins = Array.from({ length: Math.ceil(days / interval) }, (_, index) => {
    const first = new Date(start);
    first.setDate(start.getDate() + index * interval);
    const next = new Date(first);
    next.setDate(first.getDate() + interval);
    const records = recent.filter(({ time }) => time >= first.getTime() && time < next.getTime());
    return { date: ticks.format(first), successful: records.filter(({ trace }) => trace.response_status === "success").length,
      other: records.filter(({ trace }) => trace.response_status !== "success").length };
  });
  return (
    <section className="obsidian-panel" aria-labelledby="obsidian-execution-title">
      <div className="obsidian-panel__header">
        <div><h3 id="obsidian-execution-title">Execution Trends</h3><p>{projectName ?? "Project AI executions"}</p></div>
        <select className="obsidian-range" aria-label="Execution date range" value={days} onChange={(event) => setDays(Number(event.target.value))}>
          <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
        </select>
      </div>
      {!projectName || traces === undefined ? (
        <Empty>{projectName ? "AI execution records could not be loaded." : "Select a project to view recorded execution trends."}</Empty>
      ) : recent.length === 0 ? <Empty>No AI executions recorded in this date range.</Empty> : (
        <>
          <div role="img" aria-label={`Execution trend chart with ${recent.length} recorded runs in the last ${days} days`}>
            <ResponsiveContainer width="100%" height={156}>
              <BarChart data={bins} margin={{ top: 5, right: 8, bottom: 0, left: -22 }} accessibilityLayer={false}>
                <CartesianGrid vertical={false} stroke="var(--orbit-border-subtle)" />
                <XAxis dataKey="date" tick={axisStyle} axisLine={false} tickLine={false} minTickGap={5} />
                <YAxis allowDecimals={false} tick={axisStyle} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={tooltipStyle} itemStyle={{ color: "var(--orbit-text)" }} cursor={{ fill: "var(--orbit-surface-hover)" }} />
                <Bar dataKey="successful" name="Successful" stackId="runs" fill="#c6a675" isAnimationActive={false} />
                <Bar dataKey="other" name="Other outcomes" stackId="runs" fill="#8ea7bd" isAnimationActive={false} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="obsidian-execution__caption">
            <span><i style={{ background: portfolioColors[0] }} /> Successful</span>
            <span><i style={{ background: portfolioColors[3] }} /> Other outcomes</span>
            <span>{recent.length} of the latest {traces.length} records</span>
          </div>
          <details className="obsidian-chart-data">
            <summary>Execution totals by period</summary>
            <table className="obsidian-table"><thead><tr><th scope="col">Starting</th><th scope="col">Successful</th><th scope="col">Other outcomes</th></tr></thead>
              <tbody>{bins.map((bin) => <tr key={bin.date}><th scope="row">{bin.date}</th><td>{bin.successful}</td><td>{bin.other}</td></tr>)}</tbody>
            </table>
          </details>
        </>
      )}
    </section>
  );
}

export function DashboardAnalytics({ projects, traces, projectName }: {
  projects: Project[];
  traces?: AIExecutionTrace[];
  projectName?: string;
}) {
  return (
    <div className="obsidian-analytics">
      <PortfolioChart projects={projects} />
      <ExecutionChart traces={traces} projectName={projectName} />
    </div>
  );
}
