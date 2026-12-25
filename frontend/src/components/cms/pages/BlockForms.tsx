"use client";

import { ArrowDown, ArrowUp, ImagePlus, Plus, Trash2 } from "lucide-react";
import { useId, useState } from "react";
import type { ReactNode } from "react";

import { AssetField, AssetPicker } from "@/components/cms/AssetPicker";
import { RichTextEditor } from "@/components/cms/RichTextEditor";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { SelectField, TextAreaField, TextField } from "@/components/ui/Field";
import type { AdminAsset, BlockType, BoardOption } from "@/lib/api/types";
import { range } from "@/lib/cms/schema";
import { BLOCK_LABEL, PAGE_COPY } from "@/lib/copy";
import { youtubeThumbnail } from "@/lib/format";

import { blockLimits, childTypes, fromLocalInput, newUid, toEditorBlock, toLocalInput, videoIdFrom } from "./blockModel";
import type { BlockTypes, Config, EditorBlock } from "./blockModel";

export interface FormContext {
  assets: Record<string, AdminAsset>;
  addAsset: (asset: AdminAsset) => void;
  boards: BoardOption[];
  /** 블록 종류와 그 schema. 길이·개수 한도는 여기(서버)에서 읽는다. */
  types: BlockTypes;
  disabled: boolean;
}

/** 한 블록 종류의 한도 읽기. 예: const lim = limitsOf(ctx, "people"); lim("items.[].name").maxLength */
const limitsOf = (ctx: FormContext, type: BlockType) => (path: string) => blockLimits(ctx.types, type, path);

interface FormProps {
  config: Config;
  onChange: (config: Config) => void;
  ctx: FormContext;
}

/** 값 하나만 바꾼 새 설정. undefined 면 항목을 지운다. */
function patch(config: Config, key: string, value: unknown): Config {
  const next = { ...config };
  if (value === undefined) delete next[key];
  else next[key] = value;
  return next;
}

function move<T>(list: T[], from: number, to: number): T[] {
  const next = [...list];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

function IconButton({ label, onClick, disabled, children, danger }: { label: string; onClick: () => void; disabled?: boolean; children: ReactNode; danger?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className={`tap inline-flex items-center justify-center rounded-lg border border-line bg-surface hover:bg-soft disabled:opacity-40 ${danger ? "text-danger" : "text-ink"}`}
    >
      {children}
    </button>
  );
}

/** 추가·삭제·순서 바꾸기가 되는 항목 목록 */
function Repeater({
  title,
  items,
  onChange,
  blank,
  addLabel,
  max,
  render,
}: {
  title: string;
  items: Config[];
  onChange: (items: Config[]) => void;
  blank?: () => Config;
  addLabel?: string;
  /** 넣을 수 있는 최대 개수(서버 schema 의 maxItems). 없으면 제한하지 않는다. */
  max?: number;
  render: (item: Config, change: (item: Config) => void, index: number) => ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm font-semibold">{title}</p>
      {items.length === 0 ? <p className="rounded-lg border border-dashed border-line px-3 py-3 text-sm text-muted">아직 없습니다. 아래 버튼으로 추가하세요.</p> : null}
      <ol className="flex flex-col gap-3">
        {items.map((item, index) => (
          <li key={index} className="rounded-lg border border-line bg-paper p-3">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-muted">{index + 1}번</span>
              <span className="flex gap-1">
                <IconButton label={`${index + 1}번 위로`} disabled={index === 0} onClick={() => onChange(move(items, index, index - 1))}>
                  <ArrowUp className="size-4" aria-hidden />
                </IconButton>
                <IconButton label={`${index + 1}번 아래로`} disabled={index === items.length - 1} onClick={() => onChange(move(items, index, index + 1))}>
                  <ArrowDown className="size-4" aria-hidden />
                </IconButton>
                <IconButton label={`${index + 1}번 삭제`} danger onClick={() => onChange(items.filter((_, i) => i !== index))}>
                  <Trash2 className="size-4" aria-hidden />
                </IconButton>
              </span>
            </div>
            <div className="flex flex-col gap-3">{render(item, (next) => onChange(items.map((old, i) => (i === index ? next : old))), index)}</div>
          </li>
        ))}
      </ol>
      {blank && (max === undefined || items.length < max) ? (
        <Button icon={<Plus className="size-4" aria-hidden />} onClick={() => onChange([...items, blank()])}>
          {addLabel}
        </Button>
      ) : null}
      {max !== undefined && items.length >= max ? <p className="text-sm text-muted">최대 {max}개까지 넣을 수 있습니다.</p> : null}
    </div>
  );
}

function AssetConfigField({ label, value, onChange, ctx, hint }: { label: string; value: string | undefined; onChange: (id: string | undefined) => void; ctx: FormContext; hint?: string }) {
  return (
    <AssetField
      label={label}
      kind="image"
      hint={hint}
      asset={value ? ctx.assets[value] : null}
      onChange={(asset) => {
        if (asset) ctx.addAsset(asset);
        onChange(asset?.id);
      }}
    />
  );
}

/** 여러 장 사진: "사진 추가" 버튼으로 고르기 창을 연다. */
function AddPhotoButton({ onPick, disabled }: { onPick: (asset: AdminAsset) => void; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button icon={<ImagePlus className="size-4" aria-hidden />} disabled={disabled} onClick={() => setOpen(true)}>
        사진 추가
      </Button>
      <AssetPicker
        open={open}
        kind="image"
        onClose={() => setOpen(false)}
        onPick={(asset) => {
          onPick(asset);
          setOpen(false);
        }}
      />
    </>
  );
}

function Options({ items }: { items: [string | number, string][] }) {
  return (
    <>
      {items.map(([value, label]) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </>
  );
}

const SIZES: [string, string][] = [["sm", "좁게"], ["md", "보통"], ["lg", "넓게"]];
const ALIGNS: [string, string][] = [["left", "왼쪽"], ["center", "가운데"]];
const RATIOS: [string, string][] = [["auto", "원본 비율"], ["16:9", "가로로 길게 (16:9)"], ["4:3", "가로 (4:3)"], ["1:1", "정사각형"]];
const COLUMN_COUNTS: [number, string][] = [[2, "2칸"], [3, "3칸"], [4, "4칸"]];
const Grid = ({ children }: { children: ReactNode }) => <div className="grid gap-3 sm:grid-cols-2">{children}</div>;

function HeroForm({ config, onChange, ctx }: FormProps) {
  const set = (key: string, value: unknown) => onChange(patch(config, key, value));
  const lim = limitsOf(ctx, "hero");
  const link = config.link ?? { label: "", href: "" };
  const setLink = (key: string, value: string) => {
    const next = { ...link, [key]: value };
    set("link", next.label || next.href ? next : undefined);
  };
  return (
    <>
      <TextField label="큰 제목" required maxLength={lim("title").maxLength} value={config.title ?? ""} onChange={(e) => set("title", e.target.value)} />
      <TextField label="작은 제목 (선택)" maxLength={lim("subtitle").maxLength} value={config.subtitle ?? ""} onChange={(e) => set("subtitle", e.target.value || undefined)} />
      <AssetConfigField label="배경 사진 (선택)" hint="가로로 넓은 사진이 잘 어울립니다." value={config.asset_id} onChange={(id) => set("asset_id", id)} ctx={ctx} />
      <Grid>
        <SelectField label="글자 위치" value={config.align} onChange={(e) => set("align", e.target.value)}>
          <Options items={ALIGNS} />
        </SelectField>
        <SelectField label="배너 높이" value={config.height} onChange={(e) => set("height", e.target.value)}>
          <Options items={[["sm", "낮게"], ["md", "보통"], ["lg", "높게"]]} />
        </SelectField>
      </Grid>
      <SelectField label="사진 위에 덮는 색" hint="글자가 잘 안 보이면 어둡게를 고르세요." value={config.overlay} onChange={(e) => set("overlay", e.target.value)}>
        <Options items={[["none", "덮지 않음"], ["light", "밝게"], ["dark", "어둡게"]]} />
      </SelectField>
      <Grid>
        <TextField label="버튼 문구 (선택)" maxLength={lim("link.label").maxLength} value={link.label} onChange={(e) => setLink("label", e.target.value)} />
        <TextField label="버튼 연결 주소" maxLength={lim("link.href").maxLength} value={link.href} placeholder="/worship/guide" hint={PAGE_COPY.linkHint} onChange={(e) => setLink("href", e.target.value.trim())} />
      </Grid>
      <Grid>
        <TextField label="보이기 시작 (선택)" type="datetime-local" value={toLocalInput(config.starts_at)} onChange={(e) => set("starts_at", fromLocalInput(e.target.value))} />
        <TextField label="보이기 끝 (선택)" type="datetime-local" value={toLocalInput(config.ends_at)} onChange={(e) => set("ends_at", fromLocalInput(e.target.value))} />
      </Grid>
      <p className="text-sm text-muted">날짜를 비워 두면 항상 보입니다. 시각은 한국 시간입니다.</p>
    </>
  );
}

function TextForm({ config, onChange, ctx }: FormProps) {
  return (
    <>
      <TextField label="소제목 (선택)" maxLength={limitsOf(ctx, "text")("heading").maxLength} value={config.heading ?? ""} onChange={(e) => onChange(patch(config, "heading", e.target.value || undefined))} />
      <div className="flex flex-col gap-1.5">
        <p className="text-sm font-semibold">본문</p>
        <RichTextEditor ariaLabel="본문" value={config.html ?? ""} disabled={ctx.disabled} onChange={(html) => onChange(patch(config, "html", html))} />
      </div>
      <SelectField label="정렬" value={config.align} onChange={(e) => onChange(patch(config, "align", e.target.value))}>
        <Options items={ALIGNS} />
      </SelectField>
    </>
  );
}

function ImageForm({ config, onChange, ctx }: FormProps) {
  const set = (key: string, value: unknown) => onChange(patch(config, key, value));
  const lim = limitsOf(ctx, "image");
  return (
    <>
      <AssetConfigField label="사진" value={config.asset_id ?? undefined} onChange={(id) => set("asset_id", id)} ctx={ctx} />
      <TextField label="사진 설명(대체 글)" maxLength={lim("alt").maxLength} hint="사진을 볼 수 없는 분께 읽어 주는 설명입니다." value={config.alt ?? ""} onChange={(e) => set("alt", e.target.value || undefined)} />
      <TextField label="사진 아래 글 (선택)" maxLength={lim("caption").maxLength} value={config.caption ?? ""} onChange={(e) => set("caption", e.target.value || undefined)} />
      <Grid>
        <SelectField label="사진 비율" value={config.ratio} onChange={(e) => set("ratio", e.target.value)}>
          <Options items={RATIOS} />
        </SelectField>
        <SelectField label="사진 폭" value={config.width} onChange={(e) => set("width", e.target.value)}>
          <Options items={[["content", "본문 폭"], ["wide", "넓게"], ["full", "화면 가득"]]} />
        </SelectField>
      </Grid>
    </>
  );
}

function ImageListForm({ config, onChange, ctx }: FormProps) {
  const items: Config[] = config.items ?? [];
  const setItems = (next: Config[]) => onChange({ ...config, items: next });
  const lim = limitsOf(ctx, "image_list");
  const max = lim("items").maxItems;
  return (
    <>
      <Repeater
        title={`사진 ${items.length}장`}
        items={items}
        onChange={setItems}
        max={max}
        render={(item, change) => (
          <>
            <AssetConfigField label="사진" value={item.asset_id} onChange={(id) => change(patch(item, "asset_id", id))} ctx={ctx} />
            <TextField label="사진 설명(대체 글)" maxLength={lim("items.[].alt").maxLength} value={item.alt ?? ""} onChange={(e) => change(patch(item, "alt", e.target.value || undefined))} />
            <TextField label="사진 아래 글 (선택)" maxLength={lim("items.[].caption").maxLength} value={item.caption ?? ""} onChange={(e) => change(patch(item, "caption", e.target.value || undefined))} />
          </>
        )}
      />
      {max === undefined || items.length < max ? (
        <AddPhotoButton
          disabled={ctx.disabled}
          onPick={(asset) => {
            ctx.addAsset(asset);
            setItems([...items, { asset_id: asset.id, ...(asset.alt ? { alt: asset.alt } : {}) }]);
          }}
        />
      ) : null}
      <Grid>
        <SelectField label="한 줄에 보일 칸" value={config.columns} onChange={(e) => onChange({ ...config, columns: Number(e.target.value) })}>
          <Options items={COLUMN_COUNTS} />
        </SelectField>
        <SelectField label="사진 비율" value={config.ratio} onChange={(e) => onChange({ ...config, ratio: e.target.value })}>
          <Options items={RATIOS} />
        </SelectField>
      </Grid>
    </>
  );
}

function VideoForm({ config, onChange, ctx }: FormProps) {
  const raw: string = config.video_id ?? "";
  const id = videoIdFrom(raw);
  return (
    <>
      <TextField
        label="YouTube 영상 주소"
        required
        value={raw}
        placeholder="https://www.youtube.com/watch?v=…"
        hint="영상 주소를 그대로 붙여 넣으세요."
        error={raw && !id ? "YouTube 영상 주소를 알아볼 수 없습니다. 주소를 다시 확인해 주세요." : null}
        onChange={(e) => onChange({ ...config, video_id: videoIdFrom(e.target.value) ?? e.target.value })}
      />
      {id ? (
        <div className="flex items-center gap-3">
          <img src={youtubeThumbnail(id)} alt="" className="w-32 rounded-lg border border-line" />
          <p className="text-sm text-success">영상을 확인했습니다.</p>
        </div>
      ) : null}
      <TextField label="영상 제목 (선택)" maxLength={limitsOf(ctx, "video")("title").maxLength} value={config.title ?? ""} onChange={(e) => onChange(patch(config, "title", e.target.value || undefined))} />
    </>
  );
}

function ButtonForm({ config, onChange, ctx }: FormProps) {
  const lim = limitsOf(ctx, "button");
  const { minItems, maxItems } = lim("items");
  return (
    <>
      <Repeater
        title={maxItems === undefined ? "버튼" : `버튼 (${minItems ?? 0}~${maxItems}개)`}
        items={config.items ?? []}
        onChange={(items) => onChange({ ...config, items })}
        max={maxItems}
        addLabel="버튼 추가"
        blank={() => ({ label: "", href: "/", style: "secondary" })}
        render={(item, change) => (
          <>
            <TextField label="버튼 문구" required maxLength={lim("items.[].label").maxLength} value={item.label ?? ""} onChange={(e) => change({ ...item, label: e.target.value })} />
            <TextField label="연결 주소" required maxLength={lim("items.[].href").maxLength} value={item.href ?? ""} hint={PAGE_COPY.linkHint} onChange={(e) => change({ ...item, href: e.target.value.trim() })} />
            <SelectField label="모양" value={item.style} onChange={(e) => change({ ...item, style: e.target.value })}>
              <Options items={[["primary", "진한 버튼(가장 중요)"], ["secondary", "테두리 버튼"], ["link", "글자 링크"]]} />
            </SelectField>
          </>
        )}
      />
      <SelectField label="버튼 정렬" value={config.align} onChange={(e) => onChange({ ...config, align: e.target.value })}>
        <Options items={ALIGNS} />
      </SelectField>
    </>
  );
}

function BoardSelect({ value, onChange, ctx }: { value: number | undefined; onChange: (id: number | undefined) => void; ctx: FormContext }) {
  const board = ctx.boards.find((item) => item.id === value);
  return (
    <div className="flex flex-col gap-1.5">
      <SelectField label="게시판" required value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}>
        <option value="">게시판을 고르세요</option>
        {value && !board ? <option value={value}>현재 연결된 게시판</option> : null}
        {ctx.boards.map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
            {item.access === "restricted" ? " (제한)" : ""}
            {item.status !== "active" ? " (운영 중 아님)" : ""}
          </option>
        ))}
      </SelectField>
      {board?.access === "restricted" ? <p className="rounded-lg bg-warn/10 px-3 py-2 text-sm text-warn">{PAGE_COPY.restrictedBoard}</p> : null}
      {board && board.status !== "active" ? <p className="rounded-lg bg-warn/10 px-3 py-2 text-sm text-warn">운영 중이 아닌 게시판이라 방문자에게는 글이 보이지 않습니다.</p> : null}
    </div>
  );
}

function BoardLatestForm({ config, onChange, ctx }: FormProps) {
  const set = (key: string, value: unknown) => onChange(patch(config, key, value));
  const lim = limitsOf(ctx, "board_latest");
  const count = lim("count");
  return (
    <>
      <BoardSelect value={config.board_id ?? undefined} onChange={(id) => set("board_id", id)} ctx={ctx} />
      <TextField label="소제목 (선택)" maxLength={lim("heading").maxLength} value={config.heading ?? ""} onChange={(e) => set("heading", e.target.value || undefined)} />
      <Grid>
        <SelectField label="보여 줄 글 수" value={config.count} onChange={(e) => set("count", Number(e.target.value))}>
          <Options items={range(count.min ?? 1, count.max ?? config.count ?? 1).map((n) => [n, `${n}건`] as [number, string])} />
        </SelectField>
        <SelectField label="보여 주는 모양" value={config.style} onChange={(e) => set("style", e.target.value)}>
          <Options items={[["list", "목록"], ["card", "카드"], ["gallery", "사진 격자"]]} />
        </SelectField>
      </Grid>
    </>
  );
}

function GalleryForm({ config, onChange, ctx }: FormProps) {
  const set = (key: string, value: unknown) => onChange(patch(config, key, value));
  const ids: string[] = config.asset_ids ?? [];
  const lim = limitsOf(ctx, "gallery");
  const max = lim("asset_ids").maxItems;
  // 자주 쓰는 개수만 보여 준다. 서버가 허용하는 최대 개수를 넘는 것은 뺀다.
  const counts = [3, 6, 9, 12, 24, 48].filter((n) => n <= (lim("count").max ?? Infinity));
  return (
    <>
      <SelectField label="사진을 어디서 가져올까요?" value={config.source} onChange={(e) => set("source", e.target.value)}>
        <Options items={[["assets", "직접 고른 사진"], ["board", "게시판에 올라온 사진"]]} />
      </SelectField>
      {config.source === "board" ? (
        <>
          <BoardSelect value={config.board_id ?? undefined} onChange={(id) => set("board_id", id)} ctx={ctx} />
          <SelectField label="보여 줄 개수" value={config.count ?? ""} onChange={(e) => set("count", e.target.value ? Number(e.target.value) : undefined)}>
            <Options items={[["", "자동(12개)"], ...counts.map((n) => [n, `${n}개`] as [number, string])]} />
          </SelectField>
          {config.count && !counts.includes(config.count) ? <p className="text-sm text-muted">지금은 {config.count}개로 설정돼 있습니다.</p> : null}
        </>
      ) : (
        <>
          <Repeater
            title={`사진 ${ids.length}장`}
            items={ids.map((id) => ({ asset_id: id }))}
            onChange={(items) => set("asset_ids", items.map((item) => item.asset_id).filter(Boolean))}
            max={max}
            render={(item, change) => <AssetConfigField label="사진" value={item.asset_id} onChange={(id) => change({ asset_id: id })} ctx={ctx} />}
          />
          {max === undefined || ids.length < max ? (
            <AddPhotoButton
              disabled={ctx.disabled}
              onPick={(asset) => {
                ctx.addAsset(asset);
                set("asset_ids", [...ids, asset.id]);
              }}
            />
          ) : null}
        </>
      )}
      <SelectField label="한 줄에 보일 칸" value={config.columns} onChange={(e) => set("columns", Number(e.target.value))}>
        <Options items={COLUMN_COUNTS} />
      </SelectField>
    </>
  );
}

function headingField(config: Config, onChange: (config: Config) => void, maxLength: number | undefined) {
  return <TextField label="소제목 (선택)" maxLength={maxLength} value={config.heading ?? ""} onChange={(e) => onChange(patch(config, "heading", e.target.value || undefined))} />;
}

function WorshipForm({ config, onChange, ctx }: FormProps) {
  const lim = limitsOf(ctx, "worship_schedule");
  return (
    <>
      {headingField(config, onChange, lim("heading").maxLength)}
      <Repeater
        title="예배 목록"
        items={config.items ?? []}
        onChange={(items) => onChange({ ...config, items })}
        max={lim("items").maxItems}
        addLabel="예배 추가"
        blank={() => ({ name: "", time: "", place: "" })}
        render={(item, change) => (
          <>
            <TextField label="예배 이름" required maxLength={lim("items.[].name").maxLength} value={item.name ?? ""} onChange={(e) => change({ ...item, name: e.target.value })} />
            <Grid>
              <TextField label="시간" maxLength={lim("items.[].time").maxLength} placeholder="예: 주일 오전 11:00" value={item.time ?? ""} onChange={(e) => change({ ...item, time: e.target.value })} />
              <TextField label="장소" maxLength={lim("items.[].place").maxLength} placeholder="예: 본당" value={item.place ?? ""} onChange={(e) => change({ ...item, place: e.target.value })} />
            </Grid>
            <TextField label="비고 (선택)" maxLength={lim("items.[].note").maxLength} value={item.note ?? ""} onChange={(e) => change(patch(item, "note", e.target.value || undefined))} />
          </>
        )}
      />
    </>
  );
}

function PeopleForm({ config, onChange, ctx }: FormProps) {
  const lim = limitsOf(ctx, "people");
  return (
    <>
      {headingField(config, onChange, lim("heading").maxLength)}
      <Repeater
        title="섬기는 분"
        items={config.items ?? []}
        onChange={(items) => onChange({ ...config, items })}
        max={lim("items").maxItems}
        addLabel="사람 추가"
        blank={() => ({ name: "", role: "" })}
        render={(item, change) => (
          <>
            <Grid>
              <TextField label="이름" required maxLength={lim("items.[].name").maxLength} value={item.name ?? ""} onChange={(e) => change({ ...item, name: e.target.value })} />
              <TextField label="직분" maxLength={lim("items.[].role").maxLength} value={item.role ?? ""} onChange={(e) => change({ ...item, role: e.target.value })} />
            </Grid>
            <AssetConfigField label="사진 (선택)" value={item.asset_id} onChange={(id) => change(patch(item, "asset_id", id))} ctx={ctx} />
            <TextAreaField label="소개 (선택)" rows={2} maxLength={lim("items.[].description").maxLength} value={item.description ?? ""} onChange={(e) => change(patch(item, "description", e.target.value || undefined))} />
          </>
        )}
      />
    </>
  );
}

function HistoryForm({ config, onChange, ctx }: FormProps) {
  const number = (value: string) => (value === "" ? undefined : Number(value));
  const lim = limitsOf(ctx, "history");
  const year = lim("items.[].year");
  return (
    <>
      {headingField(config, onChange, lim("heading").maxLength)}
      <SelectField label="보여 주는 순서" value={config.order} onChange={(e) => onChange({ ...config, order: e.target.value })}>
        <Options items={[["asc", "오래된 것부터"], ["desc", "최근 것부터"]]} />
      </SelectField>
      <Repeater
        title="연혁"
        items={config.items ?? []}
        onChange={(items) => onChange({ ...config, items })}
        max={lim("items").maxItems}
        addLabel="연혁 추가"
        blank={() => ({ text: "" })}
        render={(item, change) => (
          <>
            <div className="grid grid-cols-2 gap-3">
              <TextField label="연도" required type="number" inputMode="numeric" min={year.min} max={year.max} value={item.year ?? ""} onChange={(e) => change(patch(item, "year", number(e.target.value)))} />
              <SelectField label="월 (선택)" value={item.month ?? ""} onChange={(e) => change(patch(item, "month", number(e.target.value)))}>
                <option value="">없음</option>
                <Options items={Array.from({ length: 12 }, (_, i) => [i + 1, `${i + 1}월`] as [number, string])} />
              </SelectField>
            </div>
            <TextAreaField label="내용" required rows={2} maxLength={lim("items.[].text").maxLength} value={item.text ?? ""} onChange={(e) => change({ ...item, text: e.target.value })} />
          </>
        )}
      />
    </>
  );
}

function MapForm({ config, onChange, ctx }: FormProps) {
  const set = (key: string, value: unknown) => onChange(patch(config, key, value));
  const lim = limitsOf(ctx, "map");
  return (
    <>
      <TextField label="교회 주소" required maxLength={lim("address").maxLength} value={config.address ?? ""} onChange={(e) => set("address", e.target.value)} />
      <TextField label="지도 링크 (선택)" maxLength={lim("map_url").maxLength} placeholder="https://…" hint="네이버·카카오 지도에서 ‘공유’로 복사한 https 주소를 붙여 넣으세요." value={config.map_url ?? ""} onChange={(e) => set("map_url", e.target.value.trim() || undefined)} />
      <TextField label="전화 (선택)" maxLength={lim("phone").maxLength} type="tel" value={config.phone ?? ""} onChange={(e) => set("phone", e.target.value || undefined)} />
      <Repeater
        title="교통편"
        items={config.transport ?? []}
        onChange={(transport) => set("transport", transport)}
        max={lim("transport").maxItems}
        addLabel="교통편 추가"
        blank={() => ({ label: "", text: "" })}
        render={(item, change) => (
          <>
            <TextField label="이름" required maxLength={lim("transport.[].label").maxLength} placeholder="예: 버스" value={item.label ?? ""} onChange={(e) => change({ ...item, label: e.target.value })} />
            <TextAreaField label="안내" required rows={2} maxLength={lim("transport.[].text").maxLength} value={item.text ?? ""} onChange={(e) => change({ ...item, text: e.target.value })} />
          </>
        )}
      />
    </>
  );
}

function SpacerForm({ config, onChange }: FormProps) {
  return (
    <SelectField label="여백 크기" value={config.size} onChange={(e) => onChange({ ...config, size: e.target.value })}>
      <Options items={SIZES} />
    </SelectField>
  );
}

interface Column {
  blocks: EditorBlock[];
}

function ColumnsForm({ config, onChange, ctx }: FormProps) {
  const columns: Column[] = config.columns ?? [];
  const [removing, setRemoving] = useState<number | null>(null);
  const groupId = useId();
  const setColumns = (next: Column[]) => onChange({ ...config, columns: next });
  const lim = limitsOf(ctx, "columns");
  const count = lim("columns");
  const maxBlocks = lim("columns.[].blocks").maxItems;
  const setCount = (count: number) => {
    if (count >= columns.length) setColumns([...columns, ...Array.from({ length: count - columns.length }, () => ({ blocks: [] }))]);
    else if (columns.slice(count).every((column) => column.blocks.length === 0)) setColumns(columns.slice(0, count));
    else setRemoving(count);
  };
  return (
    <>
      <Grid>
        <SelectField label="단 수" value={columns.length} onChange={(e) => setCount(Number(e.target.value))}>
          <Options items={range(count.minItems ?? 1, count.maxItems ?? columns.length).map((n) => [n, `${n}단`] as [number, string])} />
        </SelectField>
        <SelectField label="단 사이 간격" value={config.gap} onChange={(e) => onChange({ ...config, gap: e.target.value })}>
          <Options items={SIZES} />
        </SelectField>
      </Grid>
      <p className="text-sm text-muted">좁은 화면(휴대폰)에서는 단이 위아래로 쌓입니다.</p>
      {columns.map((column, columnIndex) => {
        const setBlocks = (blocks: EditorBlock[]) => setColumns(columns.map((old, i) => (i === columnIndex ? { blocks } : old)));
        return (
          <section key={columnIndex} aria-labelledby={`${groupId}-${columnIndex}`} className="flex flex-col gap-3 rounded-lg border-2 border-dashed border-line p-3">
            <h4 id={`${groupId}-${columnIndex}`} className="font-sans text-base font-bold">
              {columnIndex + 1}번째 단
            </h4>
            {column.blocks.map((child, index) => (
              <div key={child.uid} className="rounded-lg border border-line bg-surface p-3">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="text-sm font-bold">{BLOCK_LABEL[child.type]}</span>
                  <span className="flex gap-1">
                    <IconButton label={`${BLOCK_LABEL[child.type]} 위로`} disabled={index === 0} onClick={() => setBlocks(move(column.blocks, index, index - 1))}>
                      <ArrowUp className="size-4" aria-hidden />
                    </IconButton>
                    <IconButton label={`${BLOCK_LABEL[child.type]} 아래로`} disabled={index === column.blocks.length - 1} onClick={() => setBlocks(move(column.blocks, index, index + 1))}>
                      <ArrowDown className="size-4" aria-hidden />
                    </IconButton>
                    <IconButton label={`${BLOCK_LABEL[child.type]} 삭제`} danger onClick={() => setBlocks(column.blocks.filter((item) => item.uid !== child.uid))}>
                      <Trash2 className="size-4" aria-hidden />
                    </IconButton>
                  </span>
                </div>
                <div className="flex flex-col gap-3">
                  <BlockForm
                    type={child.type}
                    config={child.config}
                    ctx={ctx}
                    onChange={(next) => setBlocks(column.blocks.map((old) => (old.uid === child.uid ? { ...old, config: next } : old)))}
                  />
                </div>
              </div>
            ))}
            {maxBlocks === undefined || column.blocks.length < maxBlocks ? (
              <div className="flex flex-wrap gap-2">
                {childTypes(ctx.types).map((type) => (
                  <Button
                    key={type}
                    size="sm"
                    icon={<Plus className="size-4" aria-hidden />}
                    onClick={() => {
                      const config = structuredClone(ctx.types.get(type)?.default_config ?? {});
                      setBlocks([...column.blocks, { ...toEditorBlock({ type, config }), uid: newUid() }]);
                    }}
                  >
                    {BLOCK_LABEL[type]}
                  </Button>
                ))}
              </div>
            ) : null}
          </section>
        );
      })}
      <ConfirmDialog
        open={removing !== null}
        title="단 줄이기"
        message="없어지는 단에 넣은 내용도 함께 지워집니다."
        confirmLabel="지우고 줄이기"
        danger
        onClose={() => setRemoving(null)}
        onConfirm={() => {
          if (removing !== null) setColumns(columns.slice(0, removing));
          setRemoving(null);
        }}
      />
    </>
  );
}

const FORMS: Record<BlockType, (props: FormProps) => ReactNode> = {
  hero: HeroForm,
  text: TextForm,
  image: ImageForm,
  image_list: ImageListForm,
  video: VideoForm,
  button: ButtonForm,
  board_latest: BoardLatestForm,
  gallery: GalleryForm,
  worship_schedule: WorshipForm,
  people: PeopleForm,
  history: HistoryForm,
  map: MapForm,
  columns: ColumnsForm,
  spacer: SpacerForm,
};

export function BlockForm({ type, ...props }: FormProps & { type: BlockType }) {
  const Form = FORMS[type];
  return Form ? <Form {...props} /> : <p className="text-muted">이 블록은 여기에서 고칠 수 없습니다.</p>;
}
