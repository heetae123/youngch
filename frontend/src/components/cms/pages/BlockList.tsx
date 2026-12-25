"use client";

import { closestCenter, DndContext, KeyboardSensor, PointerSensor, useSensor, useSensors } from "@dnd-kit/core";
import type { DragEndEvent } from "@dnd-kit/core";
import { arrayMove, SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import clsx from "clsx";
import {
  ArrowDown, ArrowUp, CalendarClock, ChevronDown, Columns3, Copy, GalleryHorizontal, GripVertical, History, Image as ImageIcon,
  Images, LayoutTemplate, MapPin, Newspaper, Plus, RectangleHorizontal, SeparatorHorizontal, Trash2, Type, Users, Video,
} from "lucide-react";
import { useState } from "react";
import type { ComponentType, ReactNode } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { EmptyState } from "@/components/ui/Feedback";
import type { BlockType, BlockTypeDef } from "@/lib/api/types";
import { BLOCK_LABEL } from "@/lib/copy";

import { BlockForm } from "./BlockForms";
import type { FormContext } from "./BlockForms";
import { heroWindowState, newUid, problems, summarize, toEditorBlock, toPayload } from "./blockModel";
import type { EditorBlock } from "./blockModel";

const ICONS: Record<BlockType, ComponentType<{ className?: string }>> = {
  hero: LayoutTemplate,
  text: Type,
  image: ImageIcon,
  image_list: Images,
  video: Video,
  button: RectangleHorizontal,
  board_latest: Newspaper,
  gallery: GalleryHorizontal,
  worship_schedule: CalendarClock,
  people: Users,
  history: History,
  map: MapPin,
  columns: Columns3,
  spacer: SeparatorHorizontal,
};

const GROUPS: { title: string; types: BlockType[] }[] = [
  { title: "글과 버튼", types: ["hero", "text", "button"] },
  { title: "사진과 영상", types: ["image", "image_list", "gallery", "video"] },
  { title: "교회 안내", types: ["worship_schedule", "board_latest", "people", "history", "map"] },
  { title: "모양 잡기", types: ["columns", "spacer"] },
];

interface Props {
  blocks: EditorBlock[];
  onChange: (blocks: EditorBlock[]) => void;
  ctx: FormContext;
  open: Set<string>;
  setOpen: (open: Set<string>) => void;
  errors: Record<string, string[]>;
}

export function BlockList({ blocks, onChange, ctx, open, setOpen, errors }: Props) {
  const [palette, setPalette] = useState(false);
  const [deleting, setDeleting] = useState<EditorBlock | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const boardNames = new Map(ctx.boards.map((board) => [board.id, board.name]));
  const label = (type: BlockType) => ctx.types.get(type)?.label ?? BLOCK_LABEL[type];

  const toggle = (uid: string) => {
    const next = new Set(open);
    if (next.has(uid)) next.delete(uid);
    else next.add(uid);
    setOpen(next);
  };

  const reveal = (uid: string) =>
    window.setTimeout(() => document.getElementById(`block-${uid}`)?.scrollIntoView({ block: "start", behavior: "smooth" }), 80);

  const add = (def: BlockTypeDef) => {
    const block = toEditorBlock({ type: def.type, config: structuredClone(def.default_config) });
    onChange([...blocks, block]);
    setOpen(new Set(open).add(block.uid));
    setPalette(false);
    reveal(block.uid);
  };

  const duplicate = (block: EditorBlock, index: number) => {
    // toPayload → toEditorBlock 을 거쳐 단 안쪽 블록까지 새 식별자를 준다.
    const copy = { ...toEditorBlock(toPayload(block)), uid: newUid() };
    onChange([...blocks.slice(0, index + 1), copy, ...blocks.slice(index + 1)]);
    setOpen(new Set(open).add(copy.uid));
    reveal(copy.uid);
  };

  const dragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return;
    const from = blocks.findIndex((block) => block.uid === active.id);
    const to = blocks.findIndex((block) => block.uid === over.id);
    onChange(arrayMove(blocks, from, to));
  };

  const name = (id: string | number) => {
    const index = blocks.findIndex((block) => block.uid === id);
    return index < 0 ? "블록" : `${index + 1}번째 ${label(blocks[index].type)} 블록`;
  };

  const addButton = ctx.disabled ? null : (
    <Button variant="secondary" className="border-dashed !border-primary text-primary" icon={<Plus className="size-5" aria-hidden />} onClick={() => setPalette(true)}>
      블록 추가
    </Button>
  );

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-sans text-lg font-bold">
          블록 <span className="text-base font-medium text-muted">{blocks.length}개</span>
        </h2>
        {blocks.length > 1 ? (
          <Button variant="ghost" size="sm" onClick={() => setOpen(open.size ? new Set() : new Set(blocks.map((block) => block.uid)))}>
            {open.size ? "모두 접기" : "모두 펼치기"}
          </Button>
        ) : null}
      </div>

      {blocks.length === 0 ? (
        <EmptyState title="아직 블록이 없습니다" description="‘블록 추가’를 눌러 글이나 사진을 넣어 보세요. 위에서 아래로 쌓인 순서대로 화면에 보입니다." action={addButton} />
      ) : (
        <DndContext
          id="block-list"
          sensors={sensors}
          collisionDetection={closestCenter}
          onDragEnd={dragEnd}
          accessibility={{
            screenReaderInstructions: { draggable: "스페이스 키로 블록을 잡고 방향키로 옮긴 뒤 스페이스 키로 내려놓습니다. Esc 키로 취소합니다." },
            announcements: {
              onDragStart: ({ active }) => `${name(active.id)}을 잡았습니다.`,
              onDragOver: ({ over }) => (over ? `${name(over.id)} 자리로 옮기는 중입니다.` : undefined),
              onDragEnd: ({ over }) => (over ? `${name(over.id)} 자리에 놓았습니다.` : "놓았습니다."),
              onDragCancel: () => "옮기기를 취소했습니다.",
            },
          }}
        >
          <SortableContext items={blocks.map((block) => block.uid)} strategy={verticalListSortingStrategy}>
            <ol className="flex flex-col gap-3">
              {blocks.map((block, index) => (
                <BlockCard
                  key={block.uid}
                  block={block}
                  index={index}
                  total={blocks.length}
                  label={label(block.type)}
                  summary={summarize(block, boardNames)}
                  open={open.has(block.uid)}
                  disabled={ctx.disabled}
                  missing={problems(block, ctx.types)}
                  errors={errors[block.uid]}
                  onToggle={() => toggle(block.uid)}
                  onMove={(to) => onChange(arrayMove(blocks, index, to))}
                  onDuplicate={() => duplicate(block, index)}
                  onDelete={() => setDeleting(block)}
                >
                  <BlockForm
                    type={block.type}
                    config={block.config}
                    ctx={ctx}
                    onChange={(config) => onChange(blocks.map((old) => (old.uid === block.uid ? { ...old, config } : old)))}
                  />
                </BlockCard>
              ))}
            </ol>
          </SortableContext>
        </DndContext>
      )}
      {blocks.length > 0 ? addButton : null}

      <Dialog open={palette} title="어떤 블록을 넣을까요?" onClose={() => setPalette(false)} wide>
        <div className="flex flex-col gap-5">
          {GROUPS.map((group) => (
            <section key={group.title}>
              <h3 className="mb-2 font-sans text-sm font-bold text-muted">{group.title}</h3>
              <ul className="grid gap-2 sm:grid-cols-2">
                {group.types.map((type) => {
                  const def = ctx.types.get(type);
                  if (!def) return null;
                  const Icon = ICONS[type];
                  return (
                    <li key={type}>
                      <button type="button" onClick={() => add(def)} className="flex h-full min-h-16 w-full items-start gap-3 rounded-lg border border-line bg-surface p-3 text-left hover:border-primary hover:bg-soft">
                        <Icon className="mt-1 size-6 shrink-0 text-primary" />
                        <span className="min-w-0">
                          <span className="block font-semibold">{def.label}</span>
                          <span className="block text-sm leading-snug text-muted">{def.description}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        title="블록 삭제"
        message={
          deleting ? (
            <>
              <strong>{label(deleting.type)}</strong> 블록({summarize(deleting, boardNames)})을 지울까요? 저장하기 전까지는 화면을 다시 불러오면 되돌릴 수 있습니다.
            </>
          ) : null
        }
        confirmLabel="블록 삭제"
        danger
        onClose={() => setDeleting(null)}
        onConfirm={() => {
          onChange(blocks.filter((block) => block.uid !== deleting?.uid));
          setDeleting(null);
        }}
      />
    </div>
  );
}

interface CardProps {
  block: EditorBlock;
  index: number;
  total: number;
  label: string;
  summary: string;
  open: boolean;
  disabled: boolean;
  /** 저장 전에 빠뜨린 항목 안내 */
  missing: string[];
  errors?: string[];
  onToggle: () => void;
  onMove: (to: number) => void;
  onDuplicate: () => void;
  onDelete: () => void;
  children: ReactNode;
}

function BlockCard({ block, index, total, label, summary, open, disabled, missing, errors, onToggle, onMove, onDuplicate, onDelete, children }: CardProps) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id: block.uid, disabled });
  const Icon = ICONS[block.type];
  const messages = errors ? (missing.length ? missing : errors) : [];
  const windowState = block.type === "hero" ? heroWindowState(block.config) : null;
  const action = "tap inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 text-sm font-medium hover:bg-soft disabled:opacity-40 disabled:hover:bg-transparent";

  return (
    <li
      ref={setNodeRef}
      id={`block-${block.uid}`}
      data-block={block.type}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={clsx("scroll-mt-48 rounded-xl lg:scroll-mt-24 border bg-surface", errors ? "border-danger border-2" : "border-line", isDragging && "relative z-10 shadow-2xl")}
    >
      <div className="flex items-stretch gap-1 p-2">
        {disabled ? null : (
          <button
            type="button"
            ref={setActivatorNodeRef}
            {...attributes}
            {...listeners}
            aria-label={`${index + 1}번째 ${label} 블록 끌어서 옮기기`}
            className="tap inline-flex shrink-0 cursor-grab touch-none items-center justify-center rounded-lg text-muted hover:bg-soft active:cursor-grabbing"
          >
            <GripVertical className="size-5" aria-hidden />
          </button>
        )}
        <button type="button" onClick={onToggle} aria-expanded={open} className="flex min-h-11 min-w-0 flex-1 items-center gap-3 rounded-lg px-2 text-left hover:bg-soft">
          <Icon className="size-5 shrink-0 text-primary" />
          <span className="min-w-0 flex-1">
            <span className="block font-semibold leading-snug">{label}</span>
            <span className="block truncate text-sm text-muted">{summary}</span>
          </span>
          <ChevronDown className={clsx("size-5 shrink-0 text-muted transition-transform", open && "rotate-180")} aria-hidden />
        </button>
      </div>

      {windowState || (!errors && missing.length && !open) ? (
        <div className="flex flex-wrap gap-2 px-3 pb-2">
          {windowState === "before" ? <Badge tone="warn">노출 시작 전 · 지금은 방문자에게 안 보임</Badge> : null}
          {windowState === "after" ? <Badge tone="warn">노출 기간 끝남 · 방문자에게 안 보임</Badge> : null}
          {!errors && missing.length && !open ? <Badge tone="warn">입력이 필요합니다</Badge> : null}
        </div>
      ) : null}

      {messages.length ? (
        <div role="alert" className="mx-3 mb-2 rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">
          <p className="font-semibold">이 블록을 고쳐 주세요</p>
          <ul className="list-disc pl-5">
            {messages.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {open ? (
        <fieldset disabled={disabled} className="flex min-w-0 flex-col gap-4 border-t border-line p-3 sm:p-4">
          <legend className="sr-only">{label} 설정</legend>
          {!errors && missing.length ? <p className="rounded-lg bg-warn/10 px-3 py-2 text-sm text-warn">{missing[0]}</p> : null}
          {children}
        </fieldset>
      ) : null}

      {disabled ? null : (
        <div className="flex flex-wrap items-center gap-1 border-t border-line px-2 py-1">
          <button type="button" className={action} disabled={index === 0} onClick={() => onMove(index - 1)} aria-label={`${label} 블록 위로`}>
            <ArrowUp className="size-4" aria-hidden /> 위로
          </button>
          <button type="button" className={action} disabled={index === total - 1} onClick={() => onMove(index + 1)} aria-label={`${label} 블록 아래로`}>
            <ArrowDown className="size-4" aria-hidden /> 아래로
          </button>
          <span className="flex-1" />
          <button type="button" className={action} onClick={onDuplicate} aria-label={`${label} 블록 복제`}>
            <Copy className="size-4" aria-hidden /> 복제
          </button>
          <button type="button" className={clsx(action, "text-danger")} onClick={onDelete} aria-label={`${label} 블록 삭제`}>
            <Trash2 className="size-4" aria-hidden /> 삭제
          </button>
        </div>
      )}
    </li>
  );
}
