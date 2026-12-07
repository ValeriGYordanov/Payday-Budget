import { describe, expect, it } from "vitest";
import { paceTarget } from "./pace";

describe("paceTarget (integer minor units)", () => {
  it("rises linearly and rounds half up", () => {
    expect(paceTarget(3000, 1, 30)).toBe(100);
    expect(paceTarget(1000, 1, 3)).toBe(333);
    expect(paceTarget(1000, 2, 3)).toBe(667);
    expect(paceTarget(5, 1, 2)).toBe(3); // 2.5 -> 3
  });

  it("PL3 reaches the target on the payday (the line's last day) and stays flat after", () => {
    const target = 3200;
    expect(paceTarget(target, 1, 32)).toBe(100); // starts at the period start
    expect(paceTarget(target, 31, 32)).toBeLessThan(target);
    expect(paceTarget(target, 32, 32)).toBe(target); // 8 January + 31 days = 8 February
    expect(paceTarget(target, 45, 32)).toBe(target);
  });

  it("stays flat after the line length", () => {
    expect(paceTarget(1000, 3, 3)).toBe(1000);
    expect(paceTarget(1000, 40, 30)).toBe(1000);
  });
});
