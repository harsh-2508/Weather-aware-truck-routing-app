import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { TripForm } from "./TripForm";

describe("TripForm", () => {
  it("validates weight inline and submits valid preset trip", () => {
    const onSubmit = vi.fn();
    render(<TripForm isLoading={false} onSubmit={onSubmit} />);

    const weightInput = screen.getByLabelText(/load weight/i);
    fireEvent.change(weightInput, { target: { value: "150000" } });
    fireEvent.click(screen.getByRole("button", { name: /analyze routes/i }));

    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText(/between 1 and 100,000 lb/i)).toBeInTheDocument();

    fireEvent.change(weightInput, { target: { value: "42000" } });
    fireEvent.click(screen.getByRole("radio", { name: "10 mi" }));
    fireEvent.click(screen.getByRole("button", { name: /analyze routes/i }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit.mock.calls[0]?.[0]).toMatchObject({
      load_weight_lb: 42000,
      interval_mi: 10,
    });
  });
});
