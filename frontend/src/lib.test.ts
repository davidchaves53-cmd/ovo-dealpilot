import { describe, expect, it } from "vitest";
import {
  EMPTY_FILTERS, filterRecords, formatMoney, formatValueByCurrency, initials, relativeTime, scoreTone, sortRecords,
} from "./lib";
import type { Priority, Record_, ReviewStatus, Triage } from "./types";

// Minimal fictional records: only the fields the helpers read.
function rec(id: number, o: {
  triage?: Triage; priority?: Priority; score?: number; risk?: number; budget?: number | null;
  status?: ReviewStatus; brand?: string; subject?: string;
}): Record_ {
  return {
    id, email_id: `e${id}`, created_at: "2026-12-18T20:00:00+00:00", sender: `x${id}@brand${id}.example.com`,
    subject: o.subject ?? `Subject ${id}`, body: `Body ${id}`, status: o.status ?? "pending_review",
    final_subject: null, final_body: null, reviewed_at: null,
    analysis: {
      triage: o.triage ?? "legitimate_opportunity",
      deal: { brand_name: o.brand ?? `Brand ${id}`, budget_amount: o.budget === undefined ? 1000 : o.budget, currency: "USD" },
      opportunity: { priority: o.priority ?? "P2", score: o.score ?? 50 },
      risk: { score: o.risk ?? 0 },
    },
  } as unknown as Record_;
}

const RECORDS = [
  rec(1, { priority: "P2", score: 60, budget: 900, brand: "Lumen Skincare" }),
  rec(2, { priority: "P1", score: 93, budget: 4500 }),
  rec(3, { triage: "suspicious_possible_scam", priority: "P4", score: 4, risk: 95, budget: 12000 }),
  rec(4, { triage: "spam", priority: "P4", score: 0, risk: 5, budget: null }),
  rec(5, { triage: "uncertain_needs_review", priority: "P2", score: 55, budget: null, status: "approved" }),
];

describe("filterRecords", () => {
  it("returns everything with empty filters", () => {
    expect(filterRecords(RECORDS, EMPTY_FILTERS)).toHaveLength(5);
  });
  it("filters by triage, priority and status", () => {
    expect(filterRecords(RECORDS, { ...EMPTY_FILTERS, triage: "spam" }).map((r) => r.id)).toEqual([4]);
    expect(filterRecords(RECORDS, { ...EMPTY_FILTERS, priority: "P2" }).map((r) => r.id)).toEqual([1, 5]);
    expect(filterRecords(RECORDS, { ...EMPTY_FILTERS, status: "approved" }).map((r) => r.id)).toEqual([5]);
  });
  it("combines filters", () => {
    expect(filterRecords(RECORDS, { ...EMPTY_FILTERS, priority: "P2", status: "pending_review" }).map((r) => r.id)).toEqual([1]);
  });
  it("searches brand, subject and sender case-insensitively", () => {
    expect(filterRecords(RECORDS, { ...EMPTY_FILTERS, search: "lumen" }).map((r) => r.id)).toEqual([1]);
    expect(filterRecords(RECORDS, { ...EMPTY_FILTERS, search: "BRAND3.EXAMPLE" }).map((r) => r.id)).toEqual([3]);
  });
});

describe("sortRecords", () => {
  it("sorts by priority, then score", () => {
    expect(sortRecords(RECORDS, "priority").map((r) => r.id)).toEqual([2, 1, 5, 3, 4]);
  });
  it("sorts by risk", () => {
    expect(sortRecords(RECORDS, "risk")[0].id).toBe(3);
  });
  it("puts emails without a stated amount last when sorting by value", () => {
    expect(sortRecords(RECORDS, "value").map((r) => r.id)).toEqual([3, 2, 1, 5, 4]);
  });
  it("does not mutate the input", () => {
    const before = RECORDS.map((r) => r.id);
    sortRecords(RECORDS, "score");
    expect(RECORDS.map((r) => r.id)).toEqual(before);
  });
});

describe("money formatting", () => {
  it("formats known currencies", () => {
    expect(formatMoney(4500, "USD")).toBe("$4,500");
    expect(formatMoney(1400, "EUR")).toBe("€1,400");
  });
  it("handles unknown currency without inventing one", () => {
    expect(formatMoney(900, null)).toBe("900");
  });
  it("never adds different currencies together", () => {
    expect(formatValueByCurrency({ USD: 3000, EUR: 1000 })).toEqual(["$3,000", "€1,000"]);
    expect(formatValueByCurrency({})).toEqual([]);
  });
});

describe("small helpers", () => {
  it("scoreTone bands", () => {
    expect([scoreTone(90), scoreTone(50), scoreTone(10)]).toEqual(["emerald", "amber", "rose"]);
  });
  it("relativeTime", () => {
    const now = new Date("2026-12-18T21:00:00Z");
    expect(relativeTime("2026-12-18T20:59:30+00:00", now)).toBe("just now");
    expect(relativeTime("2026-12-18T20:00:00+00:00", now)).toBe("1h ago");
  });
  it("initials", () => {
    expect(initials("Lumen Skincare")).toBe("LS");
    expect(initials(null)).toBe("?");
  });
});
