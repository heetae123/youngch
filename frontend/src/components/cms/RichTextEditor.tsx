"use client";

import Image from "@tiptap/extension-image";
import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import type { Editor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import clsx from "clsx";
import { Bold, Heading2, Heading3, ImagePlus, Italic, Link2, Link2Off, List, ListOrdered, Minus, Quote, Redo2, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ComponentType } from "react";
import { createPortal } from "react-dom";

import { AssetPicker } from "@/components/cms/AssetPicker";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { TextField } from "@/components/ui/Field";
import type { AdminAsset } from "@/lib/api/types";
import { PreservedMarkup } from "@/lib/cms/editorNodes";
import { displaySrc, isAllowedHref, toHtml } from "@/lib/cms/editorHtml";

/**
 * 서식 있는 글 편집기(굵게·제목·목록·링크·사진·정렬).
 * 값은 HTML 문자열이며 서버가 저장할 때 다시 정제한다(허용 태그: docs/03-api-contract.md, backend/apps/core/sanitize.py).
 * 이 파일의 props 는 블록 편집기와 게시글 편집기가 함께 쓰는 계약이다. 바꾸지 않는다.
 */
export interface RichTextEditorProps {
  value: string;
  onChange: (html: string) => void;
  /** 접근성 이름(화면에 보이는 레이블은 부모가 그린다). */
  ariaLabel: string;
  /** 사진 넣기 버튼을 보일지. 기본 true. */
  allowImages?: boolean;
  minHeight?: number;
  disabled?: boolean;
}

/**
 * 저장되는 src 는 공개 파일 주소 그대로 두고, 편집 화면에 그릴 때만 관리자 주소로 바꾼다
 * (게시 전 파일은 공개 주소가 404 라서). getHTML() 은 노드 속성을 쓰므로 값은 바뀌지 않는다.
 */
const AdminImage = Image.extend({
  addNodeView() {
    return ({ node }) => {
      const dom = document.createElement("img");
      const apply = (attrs: Record<string, unknown>) => {
        dom.src = displaySrc(String(attrs.src ?? ""));
        dom.alt = String(attrs.alt ?? "");
        if (attrs.title) dom.title = String(attrs.title);
        for (const name of ["width", "height"] as const) {
          if (attrs[name]) dom.setAttribute(name, String(attrs[name]));
          else dom.removeAttribute(name);
        }
      };
      apply(node.attrs);
      return {
        dom,
        update: (next) => {
          if (next.type !== node.type) return false;
          apply(next.attrs);
          return true;
        },
      };
    };
  },
});

export function RichTextEditor({ value, onChange, ariaLabel, allowImages = true, minHeight = 240, disabled }: RichTextEditorProps) {
  const [linkOpen, setLinkOpen] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const change = useRef(onChange);
  /** 편집기가 마지막으로 내보냈거나 받아들인 값. 이것과 같은 value 는 다시 넣지 않는다(커서 유지). */
  const known = useRef(value);

  useEffect(() => {
    change.current = onChange;
  });

  const editor = useEditor({
    immediatelyRender: false,
    editable: !disabled,
    content: value,
    extensions: [
      StarterKit.configure({
        heading: { levels: [2, 3, 4] },
        code: false,
        codeBlock: false,
        link: { openOnClick: false, defaultProtocol: "https", HTMLAttributes: { target: null, rel: null, class: null } },
      }),
      AdminImage,
      PreservedMarkup,
    ],
    editorProps: {
      attributes: { class: "rich-text px-4 py-3 focus:outline-none", role: "textbox", "aria-multiline": "true", "aria-label": ariaLabel },
    },
    onUpdate: ({ editor: current }) => {
      const html = toHtml(current);
      known.current = html;
      change.current(html);
    },
  });

  // 바깥에서 값이 바뀐 경우(다시 불러오기·이전 버전 복원)에만 내용을 교체한다.
  useEffect(() => {
    if (!editor || value === known.current) return;
    known.current = value;
    if (value !== toHtml(editor)) editor.commands.setContent(value, { emitUpdate: false });
  }, [editor, value]);

  useEffect(() => {
    if (editor && editor.isEditable === !!disabled) editor.setEditable(!disabled, false);
  }, [editor, disabled]);

  const insertImage = (asset: AdminAsset) => {
    editor?.chain().focus().setImage({ src: asset.url, alt: asset.alt }).run();
  };

  return (
    <div className={clsx("rounded-lg border border-line bg-surface focus-within:border-primary", disabled && "bg-soft opacity-70")}>
      {editor ? <Toolbar editor={editor} disabled={!!disabled} allowImages={allowImages} onLink={() => setLinkOpen(true)} onImage={() => setPickerOpen(true)} /> : null}
      <div style={{ minHeight }} className="cursor-text [&>div>div]:min-h-[inherit] [&>div]:min-h-[inherit] [&_.ProseMirror_img.ProseMirror-selectednode]:outline-3 [&_.ProseMirror_img.ProseMirror-selectednode]:outline-primary [&_hr.ProseMirror-selectednode]:border-primary" onClick={(event) => {
        if (event.target === event.currentTarget) editor?.commands.focus("end");
      }}>
        {editor ? <EditorContent editor={editor} /> : <p className="px-4 py-3 text-muted">편집기를 준비하는 중입니다…</p>}
      </div>
      {linkOpen && editor ? <LinkDialog
          editor={editor}
          onClose={() => {
            setLinkOpen(false);
            editor.commands.focus();
          }}
        /> : null}
      {allowImages ? <AssetPicker open={pickerOpen} kind="image" title="글에 넣을 사진 고르기" onClose={() => setPickerOpen(false)} onPick={insertImage} /> : null}
    </div>
  );
}

interface ToolProps {
  label: string;
  icon: ComponentType<{ className?: string }>;
  onClick: () => void;
  active?: boolean;
  disabled?: boolean;
}

function Tool({ label, icon: Icon, onClick, active, disabled }: ToolProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={active}
      disabled={disabled}
      // 버튼을 눌러도 본문의 선택 영역이 풀리지 않게 한다.
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
      className={clsx("tap inline-flex items-center justify-center rounded-md disabled:cursor-not-allowed disabled:opacity-35", active ? "bg-primary text-white" : "text-ink hover:bg-soft")}
    >
      <Icon className="size-5" />
    </button>
  );
}

function Toolbar({ editor, disabled, allowImages, onLink, onImage }: { editor: Editor; disabled: boolean; allowImages: boolean; onLink: () => void; onImage: () => void }) {
  const state = useEditorState({
    editor,
    selector: ({ editor: current }) => ({
      bold: current.isActive("bold"),
      italic: current.isActive("italic"),
      h2: current.isActive("heading", { level: 2 }),
      h3: current.isActive("heading", { level: 3 }),
      bullet: current.isActive("bulletList"),
      ordered: current.isActive("orderedList"),
      quote: current.isActive("blockquote"),
      link: current.isActive("link"),
      undo: current.can().undo(),
      redo: current.can().redo(),
    }),
  });
  const chain = () => editor.chain().focus();

  return (
    <div role="toolbar" aria-label="글 꾸미기" className="sticky top-[3.75rem] z-10 flex flex-wrap gap-0.5 rounded-t-lg border-b border-line bg-surface p-1 lg:top-0 [dialog_&]:top-0">
      <Tool label="굵게" icon={Bold} active={state.bold} disabled={disabled} onClick={() => chain().toggleBold().run()} />
      <Tool label="기울임" icon={Italic} active={state.italic} disabled={disabled} onClick={() => chain().toggleItalic().run()} />
      <Tool label="제목" icon={Heading2} active={state.h2} disabled={disabled} onClick={() => chain().toggleHeading({ level: 2 }).run()} />
      <Tool label="소제목" icon={Heading3} active={state.h3} disabled={disabled} onClick={() => chain().toggleHeading({ level: 3 }).run()} />
      <Tool label="글머리 목록" icon={List} active={state.bullet} disabled={disabled} onClick={() => chain().toggleBulletList().run()} />
      <Tool label="번호 목록" icon={ListOrdered} active={state.ordered} disabled={disabled} onClick={() => chain().toggleOrderedList().run()} />
      <Tool label="인용" icon={Quote} active={state.quote} disabled={disabled} onClick={() => chain().toggleBlockquote().run()} />
      <Tool label="구분선" icon={Minus} disabled={disabled} onClick={() => chain().setHorizontalRule().run()} />
      <Tool label="링크 넣기" icon={Link2} active={state.link} disabled={disabled} onClick={onLink} />
      <Tool label="링크 지우기" icon={Link2Off} disabled={disabled || !state.link} onClick={() => chain().extendMarkRange("link").unsetLink().run()} />
      {allowImages ? <Tool label="사진 넣기" icon={ImagePlus} disabled={disabled} onClick={onImage} /> : null}
      <Tool label="실행 취소" icon={Undo2} disabled={disabled || !state.undo} onClick={() => chain().undo().run()} />
      <Tool label="다시 실행" icon={Redo2} disabled={disabled || !state.redo} onClick={() => chain().redo().run()} />
    </div>
  );
}

function LinkDialog({ editor, onClose }: { editor: Editor; onClose: () => void }) {
  const current = (editor.getAttributes("link").href as string | undefined) ?? "";
  const needsText = editor.state.selection.empty && !current;
  const [href, setHref] = useState(current);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);

  const apply = () => {
    const url = href.trim();
    if (!isAllowedHref(url)) {
      setError("https://, mailto:, tel: 로 시작하거나 / 로 시작하는 홈페이지 안 주소를 입력해 주세요.");
      return;
    }
    const chain = editor.chain().focus();
    if (needsText) chain.insertContent({ type: "text", text: text.trim() || url, marks: [{ type: "link", attrs: { href: url } }] }).run();
    else chain.extendMarkRange("link").setLink({ href: url }).run();
    onClose();
  };

  const enter = (event: React.KeyboardEvent) => {
    if (event.key === "Enter") {
      event.preventDefault();
      apply();
    }
  };

  return createPortal(
    <Dialog
      open
      title="링크 넣기"
      onClose={onClose}
      footer={
        <>
          {current ? (
            <Button
              onClick={() => {
                editor.chain().focus().extendMarkRange("link").unsetLink().run();
                onClose();
              }}
            >
              링크 지우기
            </Button>
          ) : null}
          <Button onClick={onClose}>취소</Button>
          <Button variant="primary" onClick={apply}>
            넣기
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <TextField label="연결할 주소" value={href} autoFocus inputMode="url" placeholder="https://… 또는 /news/notice" error={error} onKeyDown={enter} onChange={(event) => { setHref(event.target.value); setError(null); }} />
        {needsText ? <TextField label="화면에 보일 글자" value={text} onKeyDown={enter} onChange={(event) => setText(event.target.value)} hint="비워 두면 주소가 그대로 보입니다." /> : null}
      </div>
    </Dialog>,
    document.body,
  );
}
