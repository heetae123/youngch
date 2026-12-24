"use client";

import { useState } from "react";
import type { FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Feedback";
import { TextField } from "@/components/ui/Field";
import type { Resolved } from "@/lib/api/types";

import { joinAddress, parseAddress } from "./address";

function explain(result: Resolved, address: string): { tone: string; title: string; detail: string } {
  const good = "border-success/40 bg-success/10";
  const move = "border-primary/30 bg-primary/5";
  const bad = "border-danger/40 bg-danger/5";
  const warn = "border-warn/40 bg-warn/10";
  switch (result.kind) {
    case "home":
      return { tone: good, title: "홈 화면을 보여 줍니다", detail: "정상(200)입니다." };
    case "page":
      return { tone: good, title: `이 주소는 '${result.canonical_path}' 페이지를 보여 줍니다`, detail: "정상(200)입니다." };
    case "board":
      return { tone: good, title: `이 주소는 '${result.canonical_path}' 게시판을 보여 줍니다`, detail: "정상(200)입니다." };
    case "post":
      return { tone: good, title: `이 주소는 '${result.canonical_path}' 게시글을 보여 줍니다`, detail: "정상(200)입니다." };
    case "redirect":
      return {
        tone: move,
        title: `'${result.location}' 주소로 ${result.status} 이동합니다`,
        detail: "영구 이동: 방문자는 자동으로 새 주소에 도착하고, 검색엔진도 새 주소를 기억합니다.",
      };
    case "restricted":
      return { tone: warn, title: "'준비 중' 안내(403)를 보여 줍니다", detail: `'${result.title}'은(는) 아직 공개 승인 전이라 내용이 보이지 않습니다.` };
    case "gone":
      return { tone: bad, title: "'삭제됨(410)' 안내를 보여 줍니다", detail: "이 주소의 내용은 없앤 것으로 알립니다." };
    default:
      return { tone: bad, title: "'찾을 수 없음(404)' 안내를 보여 줍니다", detail: `'${address}' 에 연결된 내용이 없거나 아직 게시되지 않았습니다.` };
  }
}

export function AddressTester() {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ address: string; data: Resolved } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const parsed = parseAddress(input);
    setResult(null);
    if (!parsed) {
      setError("시험할 주소를 입력해 주세요.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const params = new URLSearchParams({ path: parsed.path, query: parsed.query });
      const response = await fetch(`/api/v1/public/resolve?${params.toString()}`, { cache: "no-store" });
      if (!response.ok) throw new Error(String(response.status));
      setResult({ address: joinAddress(parsed.path, parsed.query), data: (await response.json()) as Resolved });
    } catch {
      setError("주소를 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.");
    } finally {
      setBusy(false);
    }
  };

  const view = result ? explain(result.data, result.address) : null;

  return (
    <Card title="주소 시험해 보기">
      <form onSubmit={submit} className="flex flex-col gap-3 md:flex-row md:items-start">
        <div className="min-w-0 flex-1">
          <TextField
            label="시험할 주소"
            placeholder="/about/greeting"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            error={error}
            hint="방문자가 이 주소로 들어오면 무엇을 보게 되는지 알려 줍니다. 옛 주소 연결을 시험하면 '사용 횟수'가 1 늘어납니다."
          />
        </div>
        <Button type="submit" variant="primary" busy={busy} className="md:mt-[1.9rem]">
          시험하기
        </Button>
      </form>
      {view ? (
        <div role="status" className={`mt-4 rounded-xl border px-4 py-3 ${view.tone}`}>
          <p className="text-lg font-bold">{view.title}</p>
          <p className="text-base">{view.detail}</p>
        </div>
      ) : null}
    </Card>
  );
}
