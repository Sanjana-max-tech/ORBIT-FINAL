import { useCallback, useState } from "react";
import { ApiError } from "../api";

export type ApiState = {
  busy: boolean;
  error: ApiError | null;
  clearError: () => void;
};

/**
 * Returns a `run` helper that manages busy/error state.
 * Errors are preserved as ApiError instances so callers can inspect
 * structured blocker lists without re-parsing.
 */
export function useApi(): [ApiState, <T>(work: () => Promise<T>) => Promise<T | undefined>] {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const clearError = useCallback(() => setError(null), []);

  const run = useCallback(async <T>(work: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    setError(null);
    try {
      return await work();
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e);
      } else {
        setError(new ApiError(0, e instanceof Error ? e.message : "Request failed"));
      }
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);

  return [{ busy, error, clearError }, run];
}
