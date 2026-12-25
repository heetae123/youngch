"use client";

import { closestCenter, DndContext, KeyboardSensor, PointerSensor, useSensor, useSensors } from "@dnd-kit/core";
import type { DragEndEvent } from "@dnd-kit/core";
import { arrayMove, SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { ExternalLink, Plus } from "lucide-react";
import { useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Button, buttonClass } from "@/components/ui/Button";
import { ConfirmDialog, Dialog } from "@/components/ui/Dialog";
import { EmptyState, Spinner } from "@/components/ui/Feedback";
import { SelectField } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { adminApi, ApiError } from "@/lib/api/client";
import type { AdminMenuNode, BoardOption, PageOption } from "@/lib/api/types";
import { hasCap, useSession } from "@/lib/cms/session";
import { LoadError, NoPermission } from "@/lib/cms/states";
import { useResource } from "@/lib/cms/useResource";

import { MenuFormDialog } from "./MenuFormDialog";
import { MenuRow } from "./MenuRow";
import type { RowActions } from "./MenuRow";
import { flatten, parentOptions, siblings, withOrder } from "./tree";

export function MenuManager() {
  const { me } = useSession();
  if (!hasCap(me, "menu.manage")) return <NoPermission />;
  return <Manager />;
}

const getTree = async () => (await adminApi.get<{ items: AdminMenuNode[] }>("/menus")).items;

function Manager() {
  const toast = useToast();
  const { data, error, reload, setData } = useResource(
    async () => {
      const [tree, pages, boards] = await Promise.all([getTree(), adminApi.get<PageOption[]>("/pages/options"), adminApi.get<BoardOption[]>("/boards/options")]);
      return { tree, pages, boards };
    },
    "menus",
  );
  /** null 이면 아직 손대지 않은 상태: 좁은 화면은 접고, 넓은 화면은 펼친다. */
  const [chosen, setClosed] = useState<Set<number> | null>(null);
  const [narrow] = useState(() => window.matchMedia("(max-width: 767px)").matches);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<{ node: AdminMenuNode | null } | null>(null);
  const [moving, setMoving] = useState<AdminMenuNode | null>(null);
  const [deleting, setDeleting] = useState<AdminMenuNode | null>(null);

  if (error) return <LoadError error={error} onRetry={reload} />;
  if (!data) return <Spinner />;
  const { tree, pages, boards } = data;

  /** 화면에 먼저 반영하고, 서버가 거절하면 되돌린다. */
  const persist = async (optimistic: AdminMenuNode[], request: () => Promise<unknown>, done: string) => {
    const previous = data;
    setData({ ...data, tree: optimistic });
    setBusy(true);
    try {
      await request();
      setData({ ...previous, tree: await getTree() });
      toast.success(done);
      return true;
    } catch (caught) {
      setData(previous);
      toast.error(caught);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const order = (list: AdminMenuNode[], parentId: number | null) => ({ items: list.map((node, index) => ({ id: node.id, parent_id: parentId, sort_order: index })) });

  const reorder = (parentId: number | null, ordered: AdminMenuNode[]) =>
    persist(withOrder(tree, parentId, ordered), () => adminApi.post("/menus/reorder", order(ordered, parentId)), "메뉴 순서를 바꿨습니다.");

  const actions: RowActions = {
    busy,
    onToggleVisible: (node) => {
      const flip = (list: AdminMenuNode[]): AdminMenuNode[] => list.map((item) => (item.id === node.id ? { ...item, visible: !node.visible } : { ...item, children: flip(item.children) }));
      void persist(flip(tree), () => adminApi.patch(`/menus/${node.id}`, { visible: !node.visible }), node.visible ? `‘${node.label}’ 메뉴를 숨겼습니다.` : `‘${node.label}’ 메뉴를 다시 보이게 했습니다.`);
    },
    onMove: (node, step) => {
      const list = siblings(tree, node.parent_id);
      const from = list.findIndex((item) => item.id === node.id);
      void reorder(node.parent_id, arrayMove(list, from, from + step));
    },
    onEdit: (node) => setEditing({ node }),
    onReparent: setMoving,
    onDelete: setDeleting,
  };

  const groups = flatten(tree).filter((item) => item.node.children.length > 0);
  const closed = chosen ?? new Set(narrow ? groups.map((item) => item.node.id) : []);

  return (
    <div className="mx-auto max-w-4xl">
      <CmsPageHeader
        title="메뉴 관리"
        description="홈페이지 위쪽 메뉴입니다. 순서를 바꾸거나 숨기면 방문자 화면에 바로 반영됩니다."
        actions={
          <>
            <a href="/" target="_blank" rel="noreferrer" className={buttonClass("secondary")}>
              <ExternalLink className="size-5" aria-hidden /> 방문자 화면에서 보기
            </a>
            <Button variant="primary" icon={<Plus className="size-5" aria-hidden />} onClick={() => setEditing({ node: null })}>
              새 메뉴 추가
            </Button>
          </>
        }
      />
      {tree.length === 0 ? (
        <EmptyState title="아직 메뉴가 없습니다." action={<Button variant="primary" onClick={() => setEditing({ node: null })}>새 메뉴 추가</Button>} />
      ) : (
        <>
          {groups.length ? (
            <div className="mb-2 flex justify-end gap-1">
              <Button size="sm" variant="ghost" onClick={() => setClosed(new Set(groups.map((item) => item.node.id)))}>
                모두 접기
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setClosed(new Set())}>
                모두 펼치기
              </Button>
            </div>
          ) : null}
          <SortableList
            list={tree}
            parentId={null}
            actions={actions}
            closed={closed}
            onOpen={(id) =>
              setClosed(() => {
                const next = new Set(closed);
                if (!next.delete(id)) next.add(id);
                return next;
              })
            }
            onReorder={(parentId, ordered) => void reorder(parentId, ordered)}
          />
        </>
      )}

      {editing ? (
        <MenuFormDialog
          tree={tree}
          node={editing.node}
          pages={pages}
          boards={boards}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            reload();
          }}
        />
      ) : null}

      {moving ? (
        <MoveDialog
          tree={tree}
          node={moving}
          onClose={() => setMoving(null)}
          onMove={async (parentId) => {
            const rest = siblings(tree, parentId).filter((item) => item.id !== moving.id);
            const ok = await persist(tree, () => adminApi.post("/menus/reorder", order([...rest, moving], parentId)), `‘${moving.label}’ 메뉴를 옮겼습니다.`);
            if (ok) setMoving(null);
          }}
          busy={busy}
        />
      ) : null}

      {deleting ? <DeleteDialog node={deleting} onClose={() => setDeleting(null)} onDeleted={() => { setDeleting(null); reload(); }} /> : null}
    </div>
  );
}

interface ListProps {
  list: AdminMenuNode[];
  parentId: number | null;
  actions: RowActions;
  closed: Set<number>;
  onOpen: (id: number) => void;
  onReorder: (parentId: number | null, ordered: AdminMenuNode[]) => void;
}

/** 같은 묶음 안에서만 끌어 옮길 수 있도록 묶음마다 DndContext 를 따로 둔다. */
function SortableList({ list, parentId, actions, closed, onOpen, onReorder }: ListProps) {
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));
  const name = (id: unknown) => list.find((node) => node.id === id)?.label ?? "메뉴";

  const end = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id || actions.busy) return;
    const from = list.findIndex((node) => node.id === active.id);
    const to = list.findIndex((node) => node.id === over.id);
    onReorder(parentId, arrayMove(list, from, to));
  };

  return (
    <DndContext
      id={`menu-${parentId ?? "root"}`}
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={end}
      accessibility={{
        screenReaderInstructions: { draggable: "스페이스 키로 메뉴를 집고, 위·아래 화살표로 옮긴 뒤, 스페이스 키로 놓습니다. Esc 키는 취소입니다." },
        announcements: {
          onDragStart: ({ active }) => `${name(active.id)} 메뉴를 집었습니다.`,
          onDragOver: ({ active, over }) => (over ? `${name(active.id)} 메뉴가 ${name(over.id)} 자리에 있습니다.` : ""),
          onDragEnd: ({ active }) => `${name(active.id)} 메뉴를 놓았습니다.`,
          onDragCancel: () => "옮기기를 취소했습니다.",
        },
      }}
    >
      <SortableContext items={list.map((node) => node.id)} strategy={verticalListSortingStrategy}>
        <ul className="flex flex-col gap-2">
          {list.map((node, index) => (
            <MenuRow key={node.id} node={node} index={index} count={list.length} actions={actions} open={!closed.has(node.id)} onOpen={() => onOpen(node.id)}>
              <SortableList list={node.children} parentId={node.id} actions={actions} closed={closed} onOpen={onOpen} onReorder={onReorder} />
            </MenuRow>
          ))}
        </ul>
      </SortableContext>
    </DndContext>
  );
}

function MoveDialog({ tree, node, busy, onClose, onMove }: { tree: AdminMenuNode[]; node: AdminMenuNode; busy: boolean; onClose: () => void; onMove: (parentId: number | null) => void }) {
  const { config } = useSession();
  const [target, setTarget] = useState<number | "">(node.parent_id ?? "");
  return (
    <Dialog
      open
      title={`‘${node.label}’ 다른 묶음으로 옮기기`}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>취소</Button>
          <Button variant="primary" busy={busy} disabled={target === (node.parent_id ?? "")} onClick={() => onMove(target === "" ? null : target)}>
            옮기기
          </Button>
        </>
      }
    >
      <SelectField label="옮길 곳" value={target} hint="옮긴 메뉴는 그 묶음의 맨 아래에 놓입니다. 하위 메뉴도 함께 옮겨집니다." onChange={(event) => setTarget(event.target.value ? Number(event.target.value) : "")}>
        <option value="">맨 위(대메뉴)</option>
        {parentOptions(tree, node, config.menu_max_depth).map((option) => (
          <option key={option.id} value={option.id}>
            {option.label}
          </option>
        ))}
      </SelectField>
    </Dialog>
  );
}

function DeleteDialog({ node, onClose, onDeleted }: { node: AdminMenuNode; onClose: () => void; onDeleted: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [blocked, setBlocked] = useState(node.children.length > 0);

  if (blocked) {
    return (
      <Dialog open title="지울 수 없습니다" onClose={onClose} footer={<Button variant="primary" onClick={onClose}>확인</Button>}>
        <p>‘{node.label}’ 아래에 하위 메뉴가 있습니다. 하위 메뉴를 먼저 지우거나 다른 묶음으로 옮긴 뒤 지워 주세요. 잠시 감추기만 하려면 ‘숨기기’를 누르세요.</p>
      </Dialog>
    );
  }

  const remove = async () => {
    setBusy(true);
    try {
      await adminApi.delete(`/menus/${node.id}`);
      toast.success(`‘${node.label}’ 메뉴를 지웠습니다.`);
      onDeleted();
    } catch (error) {
      if (error instanceof ApiError && error.code === "has_children") setBlocked(true);
      else toast.error(error);
      setBusy(false);
    }
  };

  return (
    <ConfirmDialog
      open
      title="메뉴를 지울까요?"
      message={`‘${node.label}’ 메뉴가 홈페이지 위쪽 메뉴에서 사라집니다. 연결된 페이지·게시판과 그 안의 글은 지워지지 않습니다.`}
      confirmLabel="지우기"
      danger
      busy={busy}
      onClose={onClose}
      onConfirm={() => void remove()}
    />
  );
}
