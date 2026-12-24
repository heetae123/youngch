"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface State<T> {
  key: string;
  data?: T;
  error?: unknown;
}

/**
 * 목록·상세 불러오기. `key` 가 바뀌면 다시 불러오고, 늦게 도착한 예전 응답은 버린다.
 * 다시 불러오는 동안에는 이전 data 를 그대로 둔다(화면이 깜빡이지 않게).
 */
export function useResource<T>(load: () => Promise<T>, key: string) {
  const [state, setState] = useState<State<T>>({ key: "" });
  const [nonce, setNonce] = useState(0);
  const loader = useRef(load);
  const current = `${key}#${nonce}`;

  useEffect(() => {
    loader.current = load;
  });

  useEffect(() => {
    let cancelled = false;
    loader.current().then(
      (data) => {
        if (!cancelled) setState({ key: current, data });
      },
      (error: unknown) => {
        if (!cancelled) setState((previous) => ({ key: current, data: previous.data, error }));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [current]);

  const reload = useCallback(() => setNonce((value) => value + 1), []);
  const setData = useCallback((data: T) => setState((previous) => ({ ...previous, data, error: undefined })), []);
  const loading = state.key !== current;

  return { data: state.data, error: loading ? undefined : state.error, loading, reload, setData };
}
