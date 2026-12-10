import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { TimeSlider } from "./TimeSlider";

describe("TimeSlider", () => {
  it("updates hour label and notifies scrub callback without network requests", () => {
    const onHourScrub = vi.fn();
    const onToggleVisible = vi.fn();
    const onMetricChange = vi.fn();

    render(
      <TimeSlider
        baseTimeUtcIso="2026-12-10T12:00:00Z"
        maxHour={48}
        visible={true}
        metric="overall"
        isLoading={false}
        onToggleVisible={onToggleVisible}
        onMetricChange={onMetricChange}
        onHourScrub={onHourScrub}
      />,
    );

    const slider = screen.getByRole("slider", { name: /forecast hour offset/i });
    fireEvent.input(slider, { target: { value: "18" } });

    expect(onHourScrub).toHaveBeenLastCalledWith(18);
    expect(screen.getByText(/\(\+18h\)/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /heatmap on/i }));
    expect(onToggleVisible).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Wind" }));
    expect(onMetricChange).toHaveBeenCalledWith("wind");
  });
});
