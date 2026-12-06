// useResource -- GET a BFF path into {state, data, error, reload}. A null path waits (state stays "loading").
import { useCallback, useEffect, useState } from "react";
import { apiGet, type ApiError } from "./client";

export type ResourceState = "loading" | "ready" | "error";

export interface Resource<T> {
  state: ResourceState;
  data: T | undefined;
  error: ApiError | undefined;
  reload: () => void;
}

interface Snapshot<T> {
  key: string;
  state: ResourceState;
  data: T | undefined;
  error: ApiError | undefined;
}

export function useResource<T>(path: string | null): Resource<T> {
  const [tick, setTick] = useState(0);
  const key = `${String(tick)} ${path ?? ""}`;
  const [snap, setSnap] = useState<Snapshot<T> | null>(null);

  useEffect(() => {
    if (path === null) return;
    let live = true;
    void apiGet<T>(path).then((result) => {
      if (!live) return;
      setSnap(
        result.ok
          ? { key, state: "ready", data: result.data, error: undefined }
          : { key, state: "error", data: undefined, error: result },
      );
    });
    return () => {
      live = false;
    };
  }, [path, key]);

  const reload = useCallback(() => {
    setTick((t) => t + 1);
  }, []);

  // A snapshot from an earlier path or tick means the current request is still in flight.
  if (snap === null || snap.key !== key)
    return { state: "loading", data: undefined, error: undefined, reload };
  return { state: snap.state, data: snap.data, error: snap.error, reload };
}
