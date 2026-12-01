import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError, orbitApi } from "../../api";
import { ProjectChat } from "./ProjectChat";
import { CopilotMessage } from "./CopilotMessage";

afterEach(() => vi.restoreAllMocks());

it("formats Copilot guidance and renders untrusted HTML as text", () => {
  const { container } = render(<CopilotMessage text={[
    "## Validation",
    "- Review **FR-001**",
    "- Check `record_id`",
    "",
    "```python",
    "assert record_id",
    "```",
    "",
    "<img src=x onerror=alert(1)>",
  ].join("\n")} />);
  expect(screen.getByRole("heading", { name: "Validation" })).toBeInTheDocument();
  expect(screen.getByRole("list")).toHaveTextContent("Review FR-001");
  expect(container.querySelector("pre code")).toHaveTextContent("assert record_id");
  expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
  expect(container.querySelector("img")).toBeNull();
});

it("saves a reviewed clarification draft once and preserves its status when reopened", async () => {
  vi.spyOn(orbitApi, "projectChat").mockResolvedValue({
    reply: "I drafted an answer.",
    requirements: [],
    answers: [{ clarification_id: 17, answer: "Sessions last 15 minutes." }],
  });
  const save = vi.spyOn(orbitApi, "answerClarification").mockResolvedValue({
    id: 17, question: "How long do sessions last?", answer: "Sessions last 15 minutes.", status: "answered",
  });
  render(<ProjectChat projectId={8} projectName="Example project" />);

  fireEvent.click(screen.getByRole("button", { name: "Copilot" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Message ORBIT Copilot" }), {
    target: { value: "Answer clarification #17 with 15 minutes." },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(orbitApi.projectChat).toHaveBeenCalledWith(8,
    "Answer clarification #17 with 15 minutes.", [], expect.any(AbortSignal));
  const saveButton = await screen.findByRole("button", { name: "Save to project" });
  expect(save).not.toHaveBeenCalled();
  fireEvent.click(saveButton);
  expect(await screen.findByRole("button", { name: "Saved" })).toBeDisabled();
  expect(save).toHaveBeenCalledExactlyOnceWith(17, "Sessions last 15 minutes.");

  fireEvent.click(screen.getByRole("button", { name: "Close ORBIT Copilot" }));
  fireEvent.click(screen.getByRole("button", { name: "Copilot" }));
  expect(screen.getByRole("button", { name: "Saved" })).toBeDisabled();
});

it("keeps conversations isolated and restores each project when switching back", async () => {
  vi.spyOn(orbitApi, "projectChat").mockResolvedValue({ reply: "Project eight response.", requirements: [], answers: [] });
  const view = render(<ProjectChat projectId={8} projectName="Project eight" />);
  fireEvent.click(screen.getByRole("button", { name: "Copilot" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Message ORBIT Copilot" }), { target: { value: "Question for eight" } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(await screen.findByText("Project eight response.")).toBeInTheDocument();

  view.rerender(<ProjectChat projectId={9} projectName="Project nine" />);
  expect(screen.queryByText("Question for eight")).not.toBeInTheDocument();
  view.rerender(<ProjectChat projectId={8} projectName="Project eight" />);
  expect(screen.getByText("Question for eight")).toBeInTheDocument();
  expect(screen.getByText("Project eight response.")).toBeInTheDocument();
});

it.each([
  [503, "The configured AI provider is unavailable."],
  [502, "The configured AI provider returned an invalid chat response."],
])("shows the %i provider error and allows retry", async (status, message) => {
  const chat = vi.spyOn(orbitApi, "projectChat")
    .mockRejectedValueOnce(new ApiError(status, message))
    .mockResolvedValueOnce({ reply: "Recovered response.", requirements: [], answers: [] });
  render(<ProjectChat projectId={8} projectName="Example project" />);
  await act(() => { window.dispatchEvent(new Event("orbit-open-copilot")); });
  fireEvent.change(screen.getByRole("textbox", { name: "Message ORBIT Copilot" }), { target: { value: "Are you available?" } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(screen.getByRole("button", { name: "Send message" })).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(await screen.findByText("Recovered response.")).toBeInTheDocument();
  expect(chat).toHaveBeenCalledTimes(2);
});

it("restores the question for retry when a Copilot request times out", async () => {
  vi.useFakeTimers();
  try {
    const chat = vi.spyOn(orbitApi, "projectChat").mockImplementation(() => new Promise(() => {}));
    render(<ProjectChat projectId={8} />);
    fireEvent.click(screen.getByRole("button", { name: "Copilot" }));
    const composer = screen.getByRole("textbox", { name: "Message ORBIT Copilot" });
    const send = screen.getByRole("button", { name: "Send message" });
    fireEvent.change(composer, { target: { value: "Is the specification ready?" } });
    fireEvent.click(send);

    await act(() => { vi.advanceTimersByTime(305_000); });

    expect(chat.mock.calls[0][3]?.aborted).toBe(true);
    expect(screen.getByRole("alert")).toHaveTextContent("ORBIT Copilot timed out.");
    expect(composer).toHaveValue("Is the specification ready?");
    expect(send).toBeEnabled();
  } finally {
    vi.useRealTimers();
  }
});

it("discards a closed request that resolves after a new request starts", async () => {
  type Reply = Awaited<ReturnType<typeof orbitApi.projectChat>>;
  let resolveAbandoned!: (value: Reply) => void;
  let resolveActive!: (value: Reply) => void;
  const abandoned = new Promise<Reply>((resolve) => { resolveAbandoned = resolve; });
  const active = new Promise<Reply>((resolve) => { resolveActive = resolve; });
  const chat = vi.spyOn(orbitApi, "projectChat")
    .mockReturnValueOnce(abandoned)
    .mockReturnValueOnce(active);
  render(<ProjectChat projectId={8} />);

  fireEvent.click(screen.getByRole("button", { name: "Copilot" }));
  const composer = screen.getByRole("textbox", { name: "Message ORBIT Copilot" });
  fireEvent.change(composer, { target: { value: "Abandoned question" } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  fireEvent.click(screen.getByRole("button", { name: "Close ORBIT Copilot" }));
  expect(chat.mock.calls[0][3]?.aborted).toBe(true);

  fireEvent.click(screen.getByRole("button", { name: "Copilot" }));
  fireEvent.change(composer, { target: { value: "Current question" } });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(chat).toHaveBeenLastCalledWith(8, "Current question", [], expect.any(AbortSignal));
  await act(() => resolveAbandoned({ reply: "Abandoned response", requirements: [], answers: [] }));
  expect(screen.queryByText("Abandoned response")).not.toBeInTheDocument();
  expect(composer).toBeDisabled();

  await act(() => resolveActive({ reply: "Current response", requirements: [], answers: [] }));
  expect(screen.getByText("Current response")).toBeInTheDocument();
  expect(composer).toBeEnabled();
});
