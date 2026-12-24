"use client";

import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import clsx from "clsx";
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, ExternalLink, Eye, EyeOff, FolderInput, GripVertical, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button, buttonClass } from "@/components/ui/Button";
import type { AdminMenuNode } from "@/lib/api/types";
import { MENU_STATE_LABEL, MENU_TARGET_LABEL } from "@/lib/copy";

import { flatten, targetPath } from "./tree";

const STATE_TONE = { ok: "success", restricted: "info", unpublished: "warn", no_route: "warn", hidden: "neutral" } as const;

export interface RowActions {
  onToggleVisible: (node: AdminMenuNode) => void;
  onMove: (node: AdminMenuNode, step: -1 | 1) => void;
  onEdit: (node: AdminMenuNode) => void;
  onReparent: (node: AdminMenuNode) => void;
  onDelete: (node: AdminMenuNode) => void;
  busy: boolean;
}

interface Props {
  node: AdminMenuNode;
  index: number;
  count: number;
  actions: RowActions;
  open: boolean;
  onOpen: () => void;
  /** 하위 메뉴 목록 */
  children: ReactNode;
}

function Summary({ node }: { node: AdminMenuNode }) {
  if (node.target_type === "external") return <span className="break-all">{MENU_TARGET_LABEL.external} · {node.external_url}</span>;
  const target = node.page ? { kind: MENU_TARGET_LABEL.page, name: node.page.title, path: node.page.path } : node.board ? { kind: MENU_TARGET_LABEL.board, name: node.board.name, path: node.board.path } : null;
  if (!target) return <span>{node.target_type === "container" ? `묶음 · 하위 ${node.children.length}개` : `${MENU_TARGET_LABEL[node.target_type]} · 연결된 대상이 없습니다`}</span>;
  return (
    <span>
      {target.kind} · {target.name}
      {/* 주소는 줄을 따로 준다. 이름 옆에 붙이면 좁은 칸에서 주소가 글자 단위로 잘려 읽기 어렵다. */}
      {target.path ? <span className="block break-all">{target.path}</span> : null}
    </span>
  );
}

export function MenuRow({ node, index, count, actions, open, onOpen, children }: Props) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id: node.id });
  const path = targetPath(node);
  const hasChildren = node.children.length > 0;
  // 좁은 화면에서는 자주 쓰는 두 버튼만 보이고 나머지는 "더보기"로 연다.
  const [more, setMore] = useState(false);
  const extra = more ? "contents" : "hidden md:contents";
  const problems = hasChildren && !open ? flatten(node.children).filter((item) => !item.node.visible || item.node.public_state === "unpublished" || item.node.public_state === "no_route").length : 0;

  return (
    <li ref={setNodeRef} style={{ transform: CSS.Translate.toString(transform), transition }} className={clsx("min-w-0", isDragging && "relative z-10 opacity-70")}>
      <div className={clsx("flex flex-col gap-2 rounded-xl border bg-surface p-2 md:p-3 xl:flex-row xl:items-center", node.visible ? "border-line" : "border-dashed border-line bg-soft/60")}>
        {/* 넓은 화면에서는 이름과 버튼을 한 줄에 둔다(메뉴가 50개를 넘으면 두 줄 배치는 화면이 너무 길어진다). */}
        <div className="flex items-start gap-1 xl:min-w-0 xl:flex-1">
          <button
            type="button"
            ref={setActivatorNodeRef}
            {...attributes}
            {...listeners}
            aria-label={`${node.label} 순서 끌어서 바꾸기`}
            title="끌어서 순서 바꾸기"
            className="tap inline-flex shrink-0 cursor-grab touch-none items-center justify-center rounded-lg text-muted hover:bg-soft"
          >
            <GripVertical className="size-5" aria-hidden />
          </button>
          <div className="min-w-0 flex-1 pt-2">
            <p className="flex flex-wrap items-center gap-2">
              <span className="min-w-0 text-lg font-bold leading-snug">{node.label}</span>
              {node.public_state !== "ok" || !node.visible ? (
                <Badge tone={STATE_TONE[node.visible ? node.public_state : "hidden"]}>{MENU_STATE_LABEL[node.visible ? node.public_state : "hidden"]}</Badge>
              ) : null}
              {node.open_in_new_tab ? <Badge>새 창</Badge> : null}
              {problems ? <Badge tone="warn">숨겨진 하위 메뉴 {problems}개</Badge> : null}
            </p>
            <p className="text-sm text-muted">
              <Summary node={node} />
            </p>
          </div>
          {hasChildren ? (
            <button type="button" onClick={onOpen} aria-expanded={open} aria-label={`${node.label} 하위 메뉴 ${open ? "접기" : "펼치기"}`} className="tap inline-flex shrink-0 items-center justify-center gap-1 rounded-lg border border-line px-2 text-sm font-semibold hover:bg-soft">
              {node.children.length}개
              {open ? <ChevronDown className="size-5" aria-hidden /> : <ChevronRight className="size-5" aria-hidden />}
            </button>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-1 md:justify-end xl:shrink-0 xl:flex-nowrap">
          <Button size="sm" variant="ghost" aria-pressed={node.visible} disabled={actions.busy} icon={node.visible ? <Eye className="size-4" aria-hidden /> : <EyeOff className="size-4" aria-hidden />} onClick={() => actions.onToggleVisible(node)} aria-label={`${node.label} ${node.visible ? "숨기기" : "보이기"}`}>
            {node.visible ? "숨기기" : "보이기"}
          </Button>
          <Button size="sm" variant="ghost" icon={<Pencil className="size-4" aria-hidden />} onClick={() => actions.onEdit(node)} aria-label={`${node.label} 고치기`}>
            고치기
          </Button>
          <Button size="sm" variant="ghost" className="md:!hidden" aria-expanded={more} onClick={() => setMore((value) => !value)} aria-label={`${node.label} ${more ? "버튼 접기" : "더보기"}`}>
            {more ? "접기" : "더보기"}
          </Button>
          <span className={extra}>
          <Button size="sm" variant="ghost" disabled={actions.busy || index === 0} icon={<ArrowUp className="size-4" aria-hidden />} onClick={() => actions.onMove(node, -1)} aria-label={`${node.label} 위로`}>
            위로
          </Button>
          <Button size="sm" variant="ghost" disabled={actions.busy || index === count - 1} icon={<ArrowDown className="size-4" aria-hidden />} onClick={() => actions.onMove(node, 1)} aria-label={`${node.label} 아래로`}>
            아래로
          </Button>
          <Button size="sm" variant="ghost" disabled={actions.busy} icon={<FolderInput className="size-4" aria-hidden />} onClick={() => actions.onReparent(node)} aria-label={`${node.label} 다른 묶음으로 옮기기`}>
            옮기기
          </Button>
          {path && node.visible && (node.public_state === "ok" || node.public_state === "restricted") ? (
            <a href={path} target="_blank" rel="noreferrer" className={buttonClass("ghost", "sm")} aria-label={`${node.label} 방문자 화면에서 보기(새 창)`}>
              <ExternalLink className="size-4" aria-hidden /> 보기
            </a>
          ) : null}
          <Button size="sm" variant="ghost" className="!text-danger" icon={<Trash2 className="size-4" aria-hidden />} onClick={() => actions.onDelete(node)} aria-label={`${node.label} 지우기`}>
            지우기
          </Button>
          </span>
        </div>
      </div>
      {open && hasChildren ? <div className="ml-3 mt-2 border-l-2 border-line pl-2 md:ml-6 md:pl-4">{children}</div> : null}
    </li>
  );
}
