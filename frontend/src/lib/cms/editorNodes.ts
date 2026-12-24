/**
 * 편집 버튼은 없지만 서버가 허용하는 서식(표·그림 설명·정렬·위/아래첨자).
 * 정의해 두지 않으면 옮겨 온 글을 고칠 때 편집기가 조용히 지워 버린다.
 */
import { Extension, Mark, mergeAttributes, Node } from "@tiptap/react";

const Table = Node.create({
  name: "table",
  group: "block",
  content: "tableRow+",
  isolating: true,
  parseHTML: () => [{ tag: "table" }],
  renderHTML: () => ["table", ["tbody", 0]],
});

const TableRow = Node.create({
  name: "tableRow",
  content: "(tableCell | tableHeader)+",
  parseHTML: () => [{ tag: "tr" }],
  renderHTML: () => ["tr", 0],
});

const span = (name: string) => ({
  default: null as string | null,
  parseHTML: (element: HTMLElement) => element.getAttribute(name),
  renderHTML: (attrs: Record<string, unknown>) => (attrs[name] ? { [name]: attrs[name] } : {}),
});

const TableCell = Node.create({
  name: "tableCell",
  content: "block+",
  isolating: true,
  addAttributes: () => ({ colspan: span("colspan"), rowspan: span("rowspan") }),
  parseHTML: () => [{ tag: "td" }],
  renderHTML: ({ HTMLAttributes }) => ["td", mergeAttributes(HTMLAttributes), 0],
});

const TableHeader = Node.create({
  name: "tableHeader",
  content: "block+",
  isolating: true,
  addAttributes: () => ({ colspan: span("colspan"), rowspan: span("rowspan"), scope: span("scope") }),
  parseHTML: () => [{ tag: "th" }],
  renderHTML: ({ HTMLAttributes }) => ["th", mergeAttributes(HTMLAttributes), 0],
});

const Figure = Node.create({
  name: "figure",
  group: "block",
  content: "block+ figcaption?",
  parseHTML: () => [{ tag: "figure" }],
  renderHTML: () => ["figure", 0],
});

const Figcaption = Node.create({
  name: "figcaption",
  content: "inline*",
  parseHTML: () => [{ tag: "figcaption" }],
  renderHTML: () => ["figcaption", 0],
});

const Subscript = Mark.create({ name: "subscript", parseHTML: () => [{ tag: "sub" }], renderHTML: () => ["sub", 0] });
const Superscript = Mark.create({ name: "superscript", parseHTML: () => [{ tag: "sup" }], renderHTML: () => ["sup", 0] });

const Align = Extension.create({
  name: "dataAlign",
  addGlobalAttributes: () => [{ types: ["paragraph", "heading"], attributes: { "data-align": span("data-align") } }],
});

export const PreservedMarkup = Extension.create({
  name: "preservedMarkup",
  addExtensions: () => [Table, TableRow, TableCell, TableHeader, Figure, Figcaption, Subscript, Superscript, Align],
});
