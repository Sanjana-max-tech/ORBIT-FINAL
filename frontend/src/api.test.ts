import { expect, it, vi } from "vitest";
import { API_TIMEOUT_MS, orbitApi } from "./api";

it("lets an architecture generation timeout reach the browser from the server", async () => {
  vi.useFakeTimers();
  try {
    const fetchResponse = vi.fn((_url: string, init: RequestInit) => new Promise<Response>((resolve, reject) => {
      init.signal?.addEventListener("abort", () => reject(init.signal?.reason), { once: true });
      setTimeout(() => resolve(new Response(JSON.stringify({ detail: "Ollama architecture generation timed out" }), {
        status: 504,
        headers: { "Content-Type": "application/json" },
      })), API_TIMEOUT_MS + 500);
    }));
    vi.stubGlobal("fetch", fetchResponse);
    const failure = orbitApi.generateArchitecture(23).catch((error: unknown) => error);

    await vi.advanceTimersByTimeAsync(API_TIMEOUT_MS + 500);

    expect(await failure).toMatchObject({ status: 504, kind: "http", detail: "Ollama architecture generation timed out" });
    expect(fetchResponse).toHaveBeenCalledExactlyOnceWith("/api/v1/projects/23/architectures/generate",
      expect.objectContaining({ method: "POST", credentials: "same-origin" }));
  } finally {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  }
});


it("requests saved architecture views through the read-only project-authorized endpoint", async () => {
  const payload = { model: {}, views: [], human_review_required: true as const, source_current: true, architecture_status: "approved" as const };
  const fetchResponse = vi.fn().mockResolvedValue(new Response(JSON.stringify(payload), { status: 200, headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetchResponse);
  try {
    const result = await orbitApi.architectureVisualizations(42, "system_context", new AbortController().signal);
    expect(result).toEqual(payload);
    expect(fetchResponse).toHaveBeenCalledWith("/api/v1/architectures/42/visualizations?view_id=system_context",
      expect.objectContaining({ credentials: "same-origin", signal: expect.any(AbortSignal) }));
  } finally { vi.unstubAllGlobals(); }
});
