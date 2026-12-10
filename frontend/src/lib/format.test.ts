import { describe, expect, it } from "vitest";
import { formatDurationSeconds } from "./format";

describe("formatDurationSeconds", () => {
  it("formats minutes and hours cleanly", () => {
    expect(formatDurationSeconds(0)).toBe("0m");
    expect(formatDurationSeconds(2520)).toBe("42m");
    expect(formatDurationSeconds(5400)).toBe("1h 30m");
    expect(formatDurationSeconds(3590)).toBe("1h 0m");
  });
});
