import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { EvaluationsPage } from "./EvaluationsPage";

vi.mock("../../api", async (original) => ({
  ...await original<typeof import("../../api")>(),
  orbitApi: { evaluations: vi.fn().mockResolvedValue([{
    id: 9, model_name: "deterministic", mode: "deterministic", total_cases: 3,
    passed_cases: 2, summary: { model: "deterministic", total: 3, passed: 2, failed: 1 },
    created_at: "2026-11-17T16:00:00Z",
  }]) },
}));

it("keeps the evaluation page usable when the backend returns a structured summary", async () => {
  render(<EvaluationsPage />);
  expect(await screen.findByText(/"failed":1/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "View Cases" })).toBeInTheDocument();
  expect(screen.getByText("67%")).toBeInTheDocument();
});
