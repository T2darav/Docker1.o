import { describe, expect, it } from "vitest";

import { formatUsd, perDay, savingsPercent } from "./pricing";

describe("pricing copy", () => {
  it("formats whole and fractional dollars", () => {
    expect(formatUsd(1500)).toBe("$15");
    expect(formatUsd(1999)).toBe("$19.99");
  });

  it("computes the real saving of monthly over the pass", () => {
    expect(savingsPercent(1500, 2000)).toBe(25);
    expect(savingsPercent(2500, 2000)).toBe(0); // never shows a negative "saving"
  });

  it("uses the average month for subscriptions and the pass length otherwise", () => {
    expect(perDay(1500, true, 31)).toBe("$0.49");
    expect(perDay(2000, false, 30)).toBe("$0.67");
  });
});
