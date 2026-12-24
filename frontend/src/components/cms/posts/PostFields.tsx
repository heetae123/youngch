"use client";

import { RichTextEditor } from "@/components/cms/RichTextEditor";
import { Card } from "@/components/ui/Feedback";
import { TextAreaField } from "@/components/ui/Field";
import type { AdminAsset, BoardType } from "@/lib/api/types";

import { AttachmentsPanel } from "./AttachmentsPanel";
import type { FormErrors, PostForm } from "./form";
import { SermonFields } from "./SermonFields";

interface Props {
  form: PostForm;
  onChange: (patch: Partial<PostForm>) => void;
  boardType: BoardType;
  inline?: AdminAsset[];
  disabled?: boolean;
  errors: FormErrors;
}

/** 새 글과 글 고치기가 함께 쓰는 입력란: 제목 → 설교 정보 → 본문 → 첨부. */
export function PostFields({ form, onChange, boardType, inline = [], disabled = false, errors }: Props) {
  return (
    <>
      <Card>
        {/* 긴 제목이 휴대폰에서도 다 보이도록 두 줄 입력란을 쓰되 줄바꿈은 넣지 않는다 */}
        <TextAreaField
          label="제목"
          required
          rows={2}
          className="resize-none"
          value={form.title}
          maxLength={200}
          disabled={disabled}
          error={errors.title}
          onKeyDown={(event) => {
            if (event.key === "Enter") event.preventDefault();
          }}
          onChange={(event) => onChange({ title: event.target.value.replace(/[\r\n]+/g, " ") })}
        />
      </Card>
      {boardType === "video" ? (
        <Card title="설교 정보">
          <SermonFields value={form.sermon} onChange={(sermon) => onChange({ sermon })} disabled={disabled} error={errors.metadata} />
        </Card>
      ) : null}
      <Card title="본문">
        {errors.body ? (
          <p role="alert" className="mb-2 text-sm text-danger">
            {errors.body}
          </p>
        ) : null}
        {/* 휴대폰에서는 카드 여백을 줄여 꾸미기 버튼이 두 줄에 들어오게 한다 */}
        <div className="-mx-3 sm:mx-0">
          <RichTextEditor value={form.body} onChange={(body) => onChange({ body })} ariaLabel="본문" disabled={disabled} />
        </div>
      </Card>
      <Card title="사진·파일">
        <AttachmentsPanel form={form} onChange={onChange} inline={inline} disabled={disabled} error={errors.attachments} />
      </Card>
    </>
  );
}
