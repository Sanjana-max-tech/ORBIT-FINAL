import { useState } from "react";
import type { Project } from "../../api";
import { Empty, StatusBadge } from "../../components/index";
import { CreateProjectForm } from "../../app/CreateProjectForm";
import { IntakeReview } from "./IntakeReview";

type Props = {
  projects: Project[];
  selectedProjectId: number;
  onSelectProject: (id: number) => void;
  onRefresh: () => void;
  onContinue: () => void;
  onIntelligence: () => void;
};

export function ProjectsPage({
  projects,
  selectedProjectId,
  onSelectProject,
  onRefresh,
  onContinue,
  onIntelligence,
}: Props) {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const filtered = projects.filter((p) => {
    const matchesSearch =
      !search.trim() ||
      p.name.toLowerCase().includes(search.toLowerCase()) ||
      p.description?.toLowerCase().includes(search.toLowerCase()) ||
      String(p.id) === search.trim();
    const matchesStatus = statusFilter === "all" || p.status === statusFilter;
    return matchesSearch && matchesStatus;
  });

  return (
    <div className="projects-view">
      {selectedProjectId > 0 && (
        <IntakeReview key={selectedProjectId} projectId={selectedProjectId}
          onConfirmed={onRefresh} onContinue={onContinue} onIntelligence={onIntelligence} />
      )}
      {/* Header and Controls */}
      <div className="card">
        <div className="card__header card__header--split">
          <div>
            <h2 className="card__title">Project Portfolio</h2>
            <p className="card__subtitle">
              Manage and orchestrate all registered software initiatives, from initial natural-language
              intake to validated production architecture.
            </p>
          </div>
          <span className="badge badge--blue">{projects.length} Total Projects</span>
        </div>

        {/* Filters */}
        <div className="filter-bar">
          <input
            type="search"
            className="form-input"
            placeholder="Search projects by name, description, or #ID…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ maxWidth: "380px" }}
          />

          <div className="filter-group">
            <label htmlFor="status-filter" className="form-label">
              Status:
            </label>
            <select
              id="status-filter"
              className="form-select form-select--sm"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="all">All Statuses</option>
              <option value="created">Created / Draft</option>
              <option value="in_review">In Review</option>
              <option value="approved">Approved</option>
            </select>
          </div>
        </div>

        {/* Projects Table */}
        {filtered.length === 0 ? (
          <Empty>No projects match your filter criteria.</Empty>
        ) : (
          <div className="table-responsive">
            <table className="data-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Name</th>
                  <th>Status</th>
                  <th>Description</th>
                  <th style={{ textAlign: "right" }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((p) => {
                  const isCurrent = p.id === selectedProjectId;
                  return (
                    <tr key={p.id} className={isCurrent ? "tr--active" : ""}>
                      <td className="mono">#{p.id}</td>
                      <td>
                        <strong>{p.name}</strong>
                        {isCurrent && <span className="badge badge--green" style={{ marginLeft: "8px" }}>Current</span>}
                      </td>
                      <td>
                        <StatusBadge status={p.status} />
                      </td>
                      <td className="text-muted line-clamp">{p.description}</td>
                      <td style={{ textAlign: "right" }}>
                        <button
                          type="button"
                          className={`btn btn--sm ${isCurrent ? "btn--ghost" : "btn--secondary"}`}
                          onClick={() => onSelectProject(p.id)}
                        >
                          {isCurrent ? "Selected" : "Select Project"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <CreateProjectForm initialMode="quick" onCreated={(id) => {
          onRefresh();
          onSelectProject(id);
        }} />
      </div>
    </div>
  );
}
