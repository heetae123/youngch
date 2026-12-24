"use client";

import { closestCenter, DndContext, KeyboardSensor, PointerSensor, useSensor, useSensors } from "@dnd-kit/core";
import type { DragEndEvent } from "@dnd-kit/core";
import { arrayMove, SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { ArrowDown, ArrowUp, FileText, GripVertical, ImagePlus, Paperclip, Trash2 } from "lucide-react";
import { useState } from "react";

import { AssetPicker } from "@/components/cms/AssetPicker";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";
import type { AdminAsset } from "@/lib/api/types";
import { formatBytes } from "@/lib/format";

import type { FormAttachment, PostForm } from "./form";

type Group = "cover" | "images" | "files";

const ICON_BUTTON = "tap inline-flex items-center justify-center rounded-lg text-ink hover:bg-soft disabled:opacity-30";

function Thumb({ asset }: { asset: AdminAsset }) {
  return asset.kind === "image" ? (
    <img src={asset.admin_url} alt={asset.alt || ""} className="size-16 shrink-0 rounded-lg border border-line bg-soft object-cover" />
  ) : (
    <span className="flex size-16 shrink-0 items-center justify-center rounded-lg border border-line bg-soft text-muted">
      <FileText className="size-7" aria-hidden />
    </span>
  );
}

interface RowProps {
  item: FormAttachment;
  index: number;
  count: number;
  disabled: boolean;
  onCaption: (caption: string) => void;
  onMove: (to: number) => void;
  onRemove: () => void;
}

function Row({ item, index, count, disabled, onCaption, onMove, onRemove }: RowProps) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id: item.asset.id, disabled });
  const name = item.asset.filename;
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`rounded-lg border border-line bg-surface p-3 ${isDragging ? "relative z-10 shadow-lg" : ""}`}
    >
      <div className="flex items-start gap-3">
        <Thumb asset={item.asset} />
        <div className="min-w-0 flex-1">
          <a href={item.asset.admin_url} target="_blank" rel="noreferrer" className="line-clamp-2 break-all font-medium text-ink hover:underline">
            {name}
          </a>
          <p className="text-sm text-muted">{formatBytes(item.asset.size)}</p>
        </div>
      </div>
      <div className="mt-2 flex flex-col gap-1 md:flex-row md:items-center">
        <input
          value={item.caption}
          maxLength={255}
          disabled={disabled}
          onChange={(event) => onCaption(event.target.value)}
          aria-label={`${name} 설명`}
          placeholder="설명(선택)"
          className="min-h-11 w-full min-w-0 rounded-lg border border-line bg-surface px-3 text-base disabled:bg-soft md:flex-1"
        />
        {disabled ? null : (
          <div className="flex shrink-0 items-center justify-end gap-1">
            {count > 1 ? (
              <>
                <button type="button" ref={setActivatorNodeRef} {...attributes} {...listeners} aria-label={`${name} 끌어서 순서 바꾸기`} className={`${ICON_BUTTON} mr-auto cursor-grab touch-none`}>
                  <GripVertical className="size-5" aria-hidden />
                </button>
                <button type="button" onClick={() => onMove(index - 1)} disabled={index === 0} aria-label={`${name} 위로`} className={ICON_BUTTON}>
                  <ArrowUp className="size-5" aria-hidden />
                </button>
                <button type="button" onClick={() => onMove(index + 1)} disabled={index === count - 1} aria-label={`${name} 아래로`} className={ICON_BUTTON}>
                  <ArrowDown className="size-5" aria-hidden />
                </button>
              </>
            ) : null}
            <button type="button" onClick={onRemove} aria-label={`${name} 빼기`} className={`${ICON_BUTTON} gap-1.5 px-3 text-sm font-semibold text-danger`}>
              <Trash2 className="size-4" aria-hidden /> 빼기
            </button>
          </div>
        )}
      </div>
    </li>
  );
}

function SortableRows({ items, disabled, onChange }: { items: FormAttachment[]; disabled: boolean; onChange: (items: FormAttachment[]) => void }) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const ids = items.map((item) => item.asset.id);
  const dragEnd = ({ active, over }: DragEndEvent) => {
    if (over && active.id !== over.id) onChange(arrayMove(items, ids.indexOf(String(active.id)), ids.indexOf(String(over.id))));
  };
  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={dragEnd}>
      <SortableContext items={ids} strategy={verticalListSortingStrategy}>
        <ul className="flex flex-col gap-2">
          {items.map((item, index) => (
            <Row
              key={item.asset.id}
              item={item}
              index={index}
              count={items.length}
              disabled={disabled}
              onCaption={(caption) => onChange(items.map((row, i) => (i === index ? { ...row, caption } : row)))}
              onMove={(to) => onChange(arrayMove(items, index, to))}
              onRemove={() => onChange(items.filter((_, i) => i !== index))}
            />
          ))}
        </ul>
      </SortableContext>
    </DndContext>
  );
}

interface Props {
  form: PostForm;
  onChange: (patch: Partial<PostForm>) => void;
  /** 본문 속 사진(저장할 때 서버가 정리한다). 읽기 전용. */
  inline: AdminAsset[];
  disabled: boolean;
  error?: string;
}

export function AttachmentsPanel({ form, onChange, inline, disabled, error }: Props) {
  const toast = useToast();
  const [picking, setPicking] = useState<Group | null>(null);

  const pick = (asset: AdminAsset) => {
    setPicking(null);
    const item = { asset, caption: "" };
    if (picking === "cover") onChange({ cover: item });
    else if (picking === "images" || picking === "files") {
      if (form[picking].some((row) => row.asset.id === asset.id)) toast.error("이미 추가한 파일입니다.");
      else onChange({ [picking]: [...form[picking], item] });
    }
  };

  const group = (key: Group, title: string, hint: string, button: string, items: FormAttachment[], set: (items: FormAttachment[]) => void) => (
    <div className="flex flex-col gap-2">
      <div>
        <h3 className="font-sans text-base font-bold">
          {title}
          {items.length > 1 ? <span className="ml-2 text-sm font-normal text-muted">{items.length}개</span> : null}
        </h3>
        <p className="text-sm text-muted">{hint}</p>
      </div>
      {items.length ? <SortableRows items={items} disabled={disabled} onChange={set} /> : null}
      {disabled ? (
        items.length ? null : <p className="text-sm text-muted">없음</p>
      ) : (
        <Button
          className="self-start"
          onClick={() => setPicking(key)}
          icon={key === "files" ? <Paperclip className="size-4" aria-hidden /> : <ImagePlus className="size-4" aria-hidden />}
        >
          {key === "cover" && items.length ? "대표 이미지 바꾸기" : button}
        </Button>
      )}
    </div>
  );

  return (
    <div className="flex flex-col gap-6">
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      {group("files", "첨부 파일", "방문자가 내려받는 문서·파일입니다(주보, 신청서 등).", "파일 추가", form.files, (files) => onChange({ files }))}
      {group("images", "사진", "글 아래에 순서대로 모아 보여 줍니다.", "사진 추가", form.images, (images) => onChange({ images }))}
      {group("cover", "대표 이미지", "목록에 보이는 사진 1장입니다. 없으면 첫 번째 사진을 씁니다.", "대표 이미지 고르기", form.cover ? [form.cover] : [], (rows) =>
        onChange({ cover: rows[0] ?? null }),
      )}
      {inline.length ? (
        <div className="flex flex-col gap-2">
          <h3 className="font-sans text-base font-bold">본문에 넣은 사진</h3>
          <p className="text-sm text-muted">본문에서 지우면 여기에서도 빠집니다.</p>
          <ul className="flex flex-wrap gap-2">
            {inline.map((asset) => (
              <li key={asset.id}>
                <Thumb asset={asset} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <AssetPicker
        open={picking !== null}
        onClose={() => setPicking(null)}
        onPick={pick}
        kind={picking === "files" ? undefined : "image"}
        title={picking === "cover" ? "대표 이미지 고르기" : picking === "images" ? "사진 고르기" : "첨부 파일 고르기"}
      />
    </div>
  );
}
