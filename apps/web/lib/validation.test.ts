import { describe, expect, it } from "vitest";

import { errorMessage } from "./api";
import { PASSWORD_MIN_LENGTH, validateSignup } from "./validation";

const valid = { email: "ada@example.com", password: "correct horse battery", displayName: "Ada" };

describe("validateSignup", () => {
  it("accepts valid input", () => {
    expect(validateSignup(valid)).toEqual({});
  });

  it.each([
    ["email", { email: "not-an-email" }],
    ["password", { password: "x".repeat(PASSWORD_MIN_LENGTH - 1) }],
    ["password", { password: "x".repeat(129) }],
    ["displayName", { displayName: "   " }],
  ])("flags %s", (field, override) => {
    expect(validateSignup({ ...valid, ...override })).toHaveProperty(field);
  });
});

describe("errorMessage", () => {
  it("reads FastAPI error shapes", () => {
    expect(errorMessage(409, { detail: "taken" })).toBe("taken");
    expect(errorMessage(422, { detail: [{ msg: "bad email" }] })).toBe("bad email");
    expect(errorMessage(502, null)).toBe("Something went wrong. Please try again.");
  });
});
