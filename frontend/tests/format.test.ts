import { describe, expect, it } from "vitest";
import { amount, count, day, editable, plain, safeNext, seconds } from "@/lib/format";

describe("money is handled as text, never as a float", () => {
  it("keeps every digit of large and precise amounts", () => {
    expect(amount("12345678901234567.89", "USD")).toContain("12,345,678,901,234,567.89");
    expect(plain("0.10000")).toBe("0.1");
    expect(plain("100")).toBe("100");
  });
  it("shows two decimals in editable fields without losing more", () => {
    expect(editable("18775.5000")).toBe("18775.50");
    expect(editable("3.1255")).toBe("3.1255");
    expect(editable("-4")).toBe("-4.00");
    expect(editable(null)).toBe("");
  });
});

describe("dates", () => {
  it("does not shift a calendar date across time zones", () => expect(day("2026-03-01")).toBe("1 Mar 2026"));
  it("shows nothing for a missing date", () => expect(day(null)).toBe(""));
});

describe("safeNext", () => {
  it.each(["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "", null])("refuses %s", (v) => expect(safeNext(v)).toBe("/app"));
  it("keeps a path inside the application", () => expect(safeNext("/app/documents?view=review")).toBe("/app/documents?view=review"));
});

it("counts in plain words", () => { expect(count(1, "file")).toBe("1 file"); expect(count(2, "file")).toBe("2 files"); });
it("never shows a reading time of zero", () => { expect(seconds(0.03)).toBe("Under 0.1 seconds"); expect(seconds(1.24)).toBe("1.2 seconds"); });
