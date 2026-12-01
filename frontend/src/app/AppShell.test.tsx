import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { AppShell } from "./AppShell";

it("opens notification and session menus without losing the application", async () => {
  render(<AppShell projects={[]} projectId={0} stage="Dashboard" loadingProjects={false}
    projectsError={null} onDismissProjectsError={() => {}} onSelectProject={() => {}}
    onSelectStage={() => {}} onOpenCopilot={() => {}} projectForm={null}>Campaign content</AppShell>);
  fireEvent.click(screen.getByRole("button", { name: "Notifications" }));
  expect(await screen.findByText("No notifications are available.")).toBeInTheDocument();
  fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
  fireEvent.click(screen.getByRole("button", { name: /Session/ }));
  expect(await screen.findByText("Account identity is supplied by the configured API session.")).toBeInTheDocument();
  expect(screen.getByText("Campaign content")).toBeInTheDocument();
});

it("opens the connected Copilot chat", () => {
  const openCopilot = vi.fn();
  render(<AppShell projects={[]} projectId={0} stage="Dashboard" loadingProjects={false}
    projectsError={null} onDismissProjectsError={() => {}} onSelectProject={() => {}}
    onSelectStage={() => {}} onOpenCopilot={openCopilot} projectForm={null}>Campaign content</AppShell>);
  fireEvent.click(screen.getByRole("button", { name: "Open ORBIT Copilot" }));
  expect(openCopilot).toHaveBeenCalledOnce();
});
