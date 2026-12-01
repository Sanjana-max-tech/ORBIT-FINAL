import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { LogManagementPage } from "./LogManagementPage";
import { api } from "../../api";

vi.mock("../../api", () => ({
  api: vi.fn(async (path: string) => {
    if (path.includes("/summary")) return { activity: { total: 6 }, ai_executions: { total: 2, successful: 1, failed: 1, success_rate: 50, failure_rate: 50 }, background_jobs: { total: 0, completed: 0, failed: 0, running: 0, pending: 0 }, incidents: { count: null, evaluation_status: "not_evaluated" }, execution_breakdown: [], telemetry: { sources: { audit: 6 }, unavailable_sources: ["incidents"] } };
    if (path.includes("/events?")) return { items: [], total: 0, limit: 50, offset: 0, has_more: false };
    return { items: [] };
  }),
  post: vi.fn(),
}));

beforeEach(() => vi.clearAllMocks());

it("loads project dashboard telemetry and renders empty explorer state", async () => {
  render(<LogManagementPage projectId={801} />);
  expect(await screen.findByRole("heading", { name: "Log Management" })).toBeTruthy();
  await waitFor(() => expect(screen.getByText("6")).toBeTruthy());
  expect(screen.getByText("No events match these filters.")).toBeTruthy();
  expect(api).toHaveBeenCalledWith(expect.stringContaining("/projects/801/logs/summary"));
  expect(api).toHaveBeenCalledWith(expect.stringContaining("/projects/801/logs/events"));
});
