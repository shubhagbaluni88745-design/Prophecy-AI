import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";

function BoomComponent({ shouldThrow }: { shouldThrow: boolean }) {
  if (shouldThrow) {
    throw new Error("Simulated chart exception");
  }
  return <div>Safe Child Rendered</div>;
}

describe("Phase 9 Frontend ErrorBoundary", () => {
  it("catches unexpected module render errors safely without crashing the shell", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const { rerender } = render(
      <ErrorBoundary>
        <BoomComponent shouldThrow={true} />
      </ErrorBoundary>
    );

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/Module Rendering Interrupted/i)).toBeInTheDocument();
    expect(screen.getByText(/Simulated chart exception/i)).toBeInTheDocument();

    rerender(
      <ErrorBoundary>
        <BoomComponent shouldThrow={false} />
      </ErrorBoundary>
    );
    fireEvent.click(screen.getByRole("button", { name: /Reload View/i }));
    expect(screen.getByText("Safe Child Rendered")).toBeInTheDocument();
    spy.mockRestore();
  });
});
