import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { orbitApi, type Clarification } from "../../api";
import { ClarificationsPage } from "./ClarificationsPage";

const first: Clarification = {
  id: 1, question: "Which team reviews requests?", status: "unanswered",
  answer: null, category: "workflow", priority: "important",
};
const duplicate: Clarification = {
  id: 2, question: "Who reviews submitted requests?", status: "unanswered",
  answer: null, category: "workflow", priority: "important",
};

afterEach(() => vi.restoreAllMocks());

it("refreshes equivalent clarifications after an answer changes server state", async () => {
  const load = vi.spyOn(orbitApi, "clarifications")
    .mockResolvedValueOnce([first, duplicate])
    .mockResolvedValueOnce([
      { ...first, status: "answered", answer: "Department managers." },
      { ...duplicate, status: "closed" },
    ]);
  vi.spyOn(orbitApi, "answerClarification").mockResolvedValue({
    ...first, status: "answered", answer: "Department managers.",
  });

  render(<ClarificationsPage projectId={4} />);
  const question = await screen.findByText(first.question);
  const article = question.closest("article");
  expect(article).not.toBeNull();
  fireEvent.click(within(article as HTMLElement).getByRole("button", { name: "Answer" }));
  fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: "Department managers." } });
  fireEvent.click(screen.getByRole("button", { name: "Save answer" }));

  await waitFor(() => expect(load).toHaveBeenCalledTimes(2));
  await waitFor(() => {
    const duplicateCard = screen.getByText(duplicate.question).closest("article");
    expect(duplicateCard).toHaveTextContent("closed");
    expect(screen.getByRole("combobox")).toHaveValue("all");
  });
});
