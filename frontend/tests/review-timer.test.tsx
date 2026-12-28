import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useReviewTimer } from "@/lib/review-timer";

const sent: { path: string; seconds: number }[] = [];
beforeEach(() => {
  vi.useFakeTimers(); sent.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => { sent.push({ path: String(url), seconds: JSON.parse(String(init.body)).seconds }); return new Response(null, { status: 204 }); }));
});
afterEach(() => vi.useRealTimers());

it("counts only while someone is at work", async () => {
  const { result } = renderHook(() => useReviewTimer("d1", true));
  await act(async () => { vi.advanceTimersByTime(20_000); });
  dispatchEvent(new Event("pointermove"));
  await act(async () => { vi.advanceTimersByTime(30 * 60_000); });  // left the desk
  await act(async () => { await result.current(); });
  expect(sent).toHaveLength(1);
  expect(sent[0]!.path).toBe("/api/v1/documents/d1/review-time");
  expect(sent[0]!.seconds).toBeGreaterThanOrEqual(78);
  expect(sent[0]!.seconds).toBeLessThanOrEqual(81);
});

it("sends the rest on leaving, and nothing for a finished document", async () => {
  const open = renderHook(() => useReviewTimer("d1", true));
  await act(async () => { vi.advanceTimersByTime(5_000); });
  open.unmount();
  expect(sent.map((s) => s.seconds)).toEqual([5]);
  const done = renderHook(() => useReviewTimer("d2", false));
  await act(async () => { vi.advanceTimersByTime(5_000); });
  done.unmount();
  expect(sent).toHaveLength(1);
});

it("does not stop the work when the count cannot be sent", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("offline"); }));
  const { result } = renderHook(() => useReviewTimer("d1", true));
  await act(async () => { vi.advanceTimersByTime(3_000); });
  await expect(result.current()).resolves.toBeUndefined();
});
