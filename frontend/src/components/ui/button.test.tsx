import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Button } from "./button";

describe("Button", () => {
  it("exposes its accessible name and handles activation", () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Create project</Button>);

    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    expect(onClick).toHaveBeenCalledOnce();
  });
});
