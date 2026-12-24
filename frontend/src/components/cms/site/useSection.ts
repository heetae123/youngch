"use client";

import { useState } from "react";

import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError, errorMessage } from "@/lib/api/client";
import { COPY } from "@/lib/copy";

export type Values = Record<string, unknown>;

export interface Entry {
  value: Values;
  revision: number;
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** 서버가 준 필드 오류를 {필드: 문장} 으로. */
function fieldMap(error: ApiError): Record<string, string> {
  const result: Record<string, string> = {};
  for (const [name, value] of Object.entries(error.fields ?? {})) {
    result[name] = (Array.isArray(value) ? value : [value]).map((item) => (typeof item === "string" ? item : JSON.stringify(item))).join(" ");
  }
  return result;
}

/**
 * 설정 한 묶음의 편집 상태. 묶음마다 revision 을 갖고 따로 저장한다.
 * 저장이 충돌(409)해도 입력한 내용은 지우지 않는다.
 */
export function useSection(initial: Entry, load: () => Promise<Entry>, save: (value: Values, revision: number) => Promise<Entry>) {
  const toast = useToast();
  const [base, setBase] = useState(initial);
  const [draft, setDraft] = useState<Values>(initial.value);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [merged, setMerged] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const dirty = !same(draft, base.value);

  const set = (name: string, value: unknown) => {
    setDraft((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: "" }));
  };

  const submit = async () => {
    setBusy(true);
    setErrors({});
    setMessage(null);
    try {
      const saved = await save(draft, base.revision);
      setBase(saved);
      setDraft(saved.value);
      setConflict(false);
      setMerged(false);
      toast.success("저장했습니다. 홈페이지에 바로 반영됩니다.");
    } catch (error) {
      if (error instanceof ApiError && error.isConflict) {
        setConflict(true);
        setMerged(false);
        toast.error(COPY.conflict);
      } else {
        if (error instanceof ApiError) {
          const fields = fieldMap(error);
          setErrors(fields);
          setMessage([error.message, ...Object.values(fields)].join(" "));
        } else {
          setMessage(errorMessage(error));
        }
        toast.error(error);
      }
    } finally {
      setBusy(false);
    }
  };

  /** 최신 값을 불러오되, 내가 고친 칸은 그대로 둔다. */
  const reload = async () => {
    setBusy(true);
    try {
      const latest = await load();
      setDraft((current) =>
        Object.fromEntries(Object.entries(latest.value).map(([name, value]) => [name, same(current[name], base.value[name]) ? value : current[name]])),
      );
      setBase(latest);
      setConflict(false);
      setMerged(true);
    } catch (error) {
      toast.error(error);
    } finally {
      setBusy(false);
    }
  };

  const reset = () => {
    setDraft(base.value);
    setErrors({});
    setMessage(null);
    setMerged(false);
  };

  return { draft, set, setDraft, dirty, busy, conflict, merged, errors, message, submit, reload, reset };
}

export type Section = ReturnType<typeof useSection>;

/** PATCH 방식 설정 한 key 의 편집 상태. */
export function useSiteSection(key: string, initial: Entry) {
  return useSection(
    initial,
    async () => (await adminApi.get<{ settings: Record<string, Entry> }>("/site")).settings[key],
    (value, revision) => adminApi.patch<Entry>(`/site/${key}`, { value, revision }),
  );
}
