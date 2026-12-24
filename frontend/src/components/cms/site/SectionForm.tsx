"use client";

import { useEffect } from "react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Feedback";
import { COPY } from "@/lib/copy";

import type { Section } from "./useSection";

interface Props {
  title: string;
  description: string;
  section: Section;
  onDirty: (dirty: boolean) => void;
  children: ReactNode;
  /** 저장 전에 화면에서 막아야 하는 입력 오류가 있을 때 */
  invalid?: boolean;
}

export function SectionForm({ title, description, section, onDirty, children, invalid }: Props) {
  const { dirty } = section;
  useEffect(() => {
    onDirty(dirty);
  }, [dirty, onDirty]);

  return (
    <Card title={title}>
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (!invalid) void section.submit();
        }}
      >
        <p className="text-muted">{description}</p>
        {section.conflict ? (
          <div role="alert" className="flex flex-col items-start gap-2 rounded-lg border border-warn/40 bg-warn/10 px-4 py-3">
            <p>{COPY.conflict}</p>
            <p className="text-sm text-muted">다시 불러와도 내가 고친 칸은 그대로 남습니다.</p>
            <Button busy={section.busy} onClick={() => void section.reload()}>
              다시 불러오기
            </Button>
          </div>
        ) : null}
        {section.merged ? (
          <p role="status" className="rounded-lg border border-line bg-soft px-4 py-3">
            최신 내용을 불러왔습니다. 내가 고친 칸은 그대로 두었습니다. 확인한 뒤 다시 저장해 주세요.
          </p>
        ) : null}
        {children}
        {section.message ? (
          <p role="alert" className="rounded-lg border border-danger/30 bg-danger/5 px-3 py-2 text-danger">
            {section.message}
          </p>
        ) : null}
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <Button type="submit" variant="primary" busy={section.busy} disabled={!dirty || invalid || section.conflict}>
            저장하기
          </Button>
          {dirty ? (
            <>
              <Button onClick={section.reset}>되돌리기</Button>
              <span className="text-sm font-semibold text-warn">아직 저장하지 않았습니다</span>
            </>
          ) : (
            <span className="text-sm text-muted">바꾼 내용이 없습니다</span>
          )}
        </div>
      </form>
    </Card>
  );
}
