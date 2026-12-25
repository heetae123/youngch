"use client";

import { SelectField, TextAreaField, TextField } from "@/components/ui/Field";
import type { LinkItem, PageOption } from "@/lib/api/types";
import { limits } from "@/lib/cms/schema";
import { STATUS_LABEL } from "@/lib/copy";

import { AssetIdField } from "./AssetIdField";
import { FooterLinks, footerInvalid } from "./FooterLinks";
import { SectionForm } from "./SectionForm";
import { useSiteSection } from "./useSection";
import type { Entry, Section } from "./useSection";

export interface SectionProps {
  entry: Entry;
  onDirty: (dirty: boolean) => void;
  /** 이 묶음의 서버 schema(GET /admin/site 의 schemas). 글자 수·개수 한도를 여기서 읽는다. */
  schema: unknown;
}

const text = (section: Section, name: string) => String(section.draft[name] ?? "");

/** 입력 칸 하나의 값·오류·글자 수 한도. */
function bind(section: Section, name: string, schema: unknown) {
  return {
    value: text(section, name),
    error: section.errors[name] || null,
    maxLength: limits(schema, name).maxLength,
    onChange: (event: { target: { value: string } }) => section.set(name, event.target.value),
  };
}

export function IdentitySection({ entry, onDirty, schema }: SectionProps) {
  const section = useSiteSection("identity", entry);
  return (
    <SectionForm title="기본 정보" description="홈페이지 머리말에 보이는 교회 이름, 한 줄 소개, 로고입니다." section={section} onDirty={onDirty}>
      <TextField label="교회 이름" {...bind(section, "name", schema)} />
      <TextField label="한 줄 소개" {...bind(section, "tagline", schema)} />
      <AssetIdField label="로고" id={(section.draft.logo_asset_id as string | null) ?? null} onChange={(id) => section.set("logo_asset_id", id)} error={section.errors.logo_asset_id} hint="로고를 지우면 교회 이름 글자가 대신 보입니다." />
    </SectionForm>
  );
}

export function ContactSection({ entry, onDirty, schema }: SectionProps) {
  const section = useSiteSection("contact", entry);
  return (
    <SectionForm title="연락처" description="바닥글과 ‘오시는 길’에서 방문자에게 보이는 정보입니다." section={section} onDirty={onDirty}>
      <TextField label="주소" {...bind(section, "address", schema)} />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="전화번호" type="tel" {...bind(section, "phone", schema)} />
        <TextField label="팩스" type="tel" {...bind(section, "fax", schema)} />
      </div>
      <TextField label="이메일" type="email" {...bind(section, "email", schema)} />
      <TextField label="사무실 근무 시간" placeholder="화~금 09:00 ~ 17:00" {...bind(section, "office_hours", schema)} />
    </SectionForm>
  );
}

export function FooterSection({ entry, onDirty, schema }: SectionProps) {
  const section = useSiteSection("footer", entry);
  const links = (section.draft.links as LinkItem[] | undefined) ?? [];
  return (
    <SectionForm title="바닥글" description="모든 화면 맨 아래에 보이는 저작권 문구와 바로가기입니다." section={section} onDirty={onDirty} invalid={footerInvalid(links)}>
      <TextField label="저작권 문구" {...bind(section, "copyright", schema)} />
      <FooterLinks links={links} schema={schema} onChange={(next) => section.set("links", next)} />
    </SectionForm>
  );
}

const SOCIAL = [
  ["youtube", "유튜브 주소"],
  ["instagram", "인스타그램 주소"],
  ["blog", "블로그 주소"],
] as const;

const webError = (value: string) => (value && !/^https?:\/\/[^/\s\\]+[^\s\\]*$/i.test(value) ? "https:// 로 시작하는 전체 주소를 붙여 넣어 주세요." : null);

export function SocialSection({ entry, onDirty, schema }: SectionProps) {
  const section = useSiteSection("social", entry);
  const invalid = SOCIAL.some(([name]) => webError(text(section, name)));
  return (
    <SectionForm title="SNS" description="교회의 SNS 주소입니다. 비워 두면 해당 아이콘이 보이지 않습니다." section={section} onDirty={onDirty} invalid={invalid}>
      {SOCIAL.map(([name, label]) => (
        <TextField key={name} label={label} inputMode="url" placeholder="https://" {...bind(section, name, schema)} error={webError(text(section, name)) ?? (section.errors[name] || null)} />
      ))}
    </SectionForm>
  );
}

export function SeoSection({ entry, onDirty, schema }: SectionProps) {
  const section = useSiteSection("seo", entry);
  const descriptionMax = limits(schema, "default_description").maxLength;
  return (
    <SectionForm title="검색 노출 기본값" description="네이버·구글 검색 결과나 링크를 공유했을 때 보이는 기본 문구입니다. 페이지·글에서 따로 정하면 그 값이 먼저 쓰입니다." section={section} onDirty={onDirty}>
      <TextField label="기본 제목" {...bind(section, "default_title", schema)} />
      <TextField label="제목 뒤에 붙는 말" hint="예) ‘ | 영흥교회’ → ‘인사말 | 영흥교회’" {...bind(section, "title_suffix", schema)} />
      <TextAreaField label="기본 설명" rows={3} hint={descriptionMax ? `${text(section, "default_description").length}/${descriptionMax}자` : undefined} {...bind(section, "default_description", schema)} />
      <AssetIdField label="공유할 때 보이는 대표 사진" id={(section.draft.og_asset_id as string | null) ?? null} onChange={(id) => section.set("og_asset_id", id)} error={section.errors.og_asset_id} hint="카카오톡 등으로 주소를 보낼 때 함께 보입니다. 가로로 긴 사진(1200×630)이 좋습니다." />
    </SectionForm>
  );
}

/** <meta … content="abc"> 를 통째로 붙여 넣어도 값만 남긴다. */
function metaContent(raw: string): string {
  return /content\s*=\s*["']([^"']*)["']/i.exec(raw)?.[1] ?? raw;
}

export function VerificationSection({ entry, onDirty, schema }: SectionProps) {
  const section = useSiteSection("verification", entry);
  return (
    <SectionForm title="검색엔진 소유 확인" description="네이버 서치어드바이저나 구글 서치 콘솔에 홈페이지를 등록할 때, ‘이 홈페이지의 주인이 맞다’고 확인하는 값입니다. 등록하지 않았다면 비워 두세요." section={section} onDirty={onDirty}>
      {(
        [
          ["naver", "네이버 확인 값", "서치어드바이저의 ‘HTML 태그’ 방식에서 나오는 값입니다. 태그를 통째로 붙여 넣어도 됩니다."],
          ["google", "구글 확인 값", "서치 콘솔의 ‘HTML 태그’ 방식에서 나오는 값입니다. 태그를 통째로 붙여 넣어도 됩니다."],
        ] as const
      ).map(([name, label, hint]) => (
        <TextField key={name} label={label} hint={hint} spellCheck={false} {...bind(section, name, schema)} onChange={(event) => section.set(name, metaContent(event.target.value).slice(0, limits(schema, name).maxLength))} />
      ))}
    </SectionForm>
  );
}

export function HomeSection({ entry, onDirty, pages }: Omit<SectionProps, "schema"> & { pages: PageOption[] }) {
  const section = useSiteSection("home", entry);
  const id = (section.draft.page_id as number | null) ?? null;
  const chosen = pages.find((page) => page.id === id);
  return (
    <SectionForm title="홈 화면" description="홈페이지 주소로 처음 들어온 방문자에게 보여 줄 페이지를 고릅니다." section={section} onDirty={onDirty}>
      <SelectField label="홈 화면으로 쓸 페이지" value={id ?? ""} error={section.errors.page_id || null} onChange={(event) => section.set("page_id", event.target.value ? Number(event.target.value) : null)}>
        <option value="">지정하지 않음</option>
        {pages.map((page) => (
          <option key={page.id} value={page.id}>
            {page.title} ({STATUS_LABEL[page.status]})
          </option>
        ))}
      </SelectField>
      {chosen && (chosen.status !== "published" || chosen.access === "restricted") ? (
        <p role="status" className="rounded-lg border border-warn/40 bg-warn/10 px-3 py-2">
          이 페이지는 방문자에게 보이지 않는 상태입니다. 홈 화면으로 쓰려면 먼저 게시해 주세요.
        </p>
      ) : null}
    </SectionForm>
  );
}
