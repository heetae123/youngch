import type { PublicBlock } from "@/lib/api/types";
import { BoardLatestBlock, GalleryBlock } from "./BoardBlocks";
import { HeroBlock } from "./HeroBlock";
import { HistoryBlock, MapBlock, PeopleBlock, WorshipScheduleBlock } from "./InfoBlocks";
import { ButtonBlock, ImageBlock, ImageListBlock, TextBlock, VideoBlock } from "./MediaBlocks";
import { list } from "./shared";

/**
 * 블록 렌더러(공개 화면과 CMS 미리보기가 같이 쓴다 — ADR-002).
 * 서버·클라이언트 컴포넌트 양쪽에서 import 할 수 있어야 하므로
 * 이 파일과 하위 블록 컴포넌트는 async 함수·server-only 모듈·브라우저 전용 API 를 쓰지 않는다.
 * 폭 대응은 화면 폭이 아니라 컨테이너 폭(@xl 등) 기준 → 좁은 미리보기 틀에서도 같은 모양이 나온다.
 */

interface Context {
  home: boolean;
  firstHeroId: number | null;
}

const SPACER: Record<string, string> = { sm: "h-2", md: "h-8", lg: "h-16" };
const GAP: Record<string, string> = { sm: "gap-3", md: "gap-6", lg: "gap-10" };
const COLUMN_COUNT: Record<number, string> = { 1: "", 2: "@2xl:grid-cols-2", 3: "@2xl:grid-cols-3" };

/** 배너 게시 기간. 미리보기에서는 기간과 상관없이 보여 준다. */
function inPeriod(block: PublicBlock, now: number): boolean {
  if (block.type !== "hero") return true;
  const { starts_at: start, ends_at: end } = block.config;
  return !(start && Date.parse(start) > now) && !(end && Date.parse(end) < now);
}

/** 화면에 아무것도 그리지 않는 블록(빈 여백이 남지 않게 미리 거른다). 주소가 없는 게시판은 눌러도 갈 곳이 없다. */
function hidden(block: PublicBlock): boolean {
  if (block.type === "board_latest") return !block.data?.board?.path;
  if (block.type === "gallery" && block.config.source === "board") return !block.data?.board?.path;
  return false;
}

function Block({ block, context }: { block: PublicBlock; context: Context }) {
  switch (block.type) {
    case "hero": {
      const first = block.id === context.firstHeroId;
      return <HeroBlock block={block} asH1={context.home && first} eager={first} bleed={context.home} />;
    }
    case "text":
      return <TextBlock block={block} />;
    case "image":
      return <ImageBlock block={block} />;
    case "image_list":
      return <ImageListBlock block={block} />;
    case "video":
      return <VideoBlock block={block} />;
    case "button":
      return <ButtonBlock block={block} />;
    case "board_latest":
      return <BoardLatestBlock block={block} />;
    case "gallery":
      return <GalleryBlock block={block} />;
    case "worship_schedule":
      return <WorshipScheduleBlock block={block} />;
    case "people":
      return <PeopleBlock block={block} />;
    case "history":
      return <HistoryBlock block={block} />;
    case "map":
      return <MapBlock block={block} />;
    case "columns": {
      const columns = list<{ blocks: Partial<PublicBlock>[] }>(block.config.columns);
      return (
        <div className={`grid ${GAP[block.config.gap] ?? GAP.md} ${COLUMN_COUNT[columns.length] ?? ""}`}>
          {columns.map((column, i) => (
            <div key={i} className="@container min-w-0 space-y-6">
              {list<Partial<PublicBlock>>(column.blocks).map((child, j) => (
                <Block
                  key={j}
                  context={context}
                  // 자식은 부모가 받은 에셋 묶음을 함께 쓴다
                  block={{ id: -(block.id * 1000 + i * 100 + j), type: child.type!, config: child.config ?? {}, data: child.data ?? block.data }}
                />
              ))}
            </div>
          ))}
        </div>
      );
    }
    case "spacer":
      return <div aria-hidden className={SPACER[block.config.size] ?? SPACER.md} />;
    default:
      return null;
  }
}

function prepare(blocks: PublicBlock[], preview: boolean) {
  const now = Date.now();
  return blocks.filter((block) => !hidden(block) && (preview || inPeriod(block, now)));
}

export function BlockRenderer({ blocks, preview = false }: { blocks: PublicBlock[]; preview?: boolean }) {
  const visible = prepare(blocks, preview);
  const context: Context = { home: false, firstHeroId: visible.find((block) => block.type === "hero")?.id ?? null };
  return (
    <div className="@container space-y-10">
      {visible.map((block) => (
        <div key={block.id} data-block-type={block.type} className="min-w-0">
          <Block block={block} context={context} />
        </div>
      ))}
    </div>
  );
}

/** 홈 화면: 배너는 화면 폭 전체, 나머지는 가운데 정렬. 첫 배너 제목이 h1 이 된다. */
export function HomeBlocks({ blocks, fallbackTitle }: { blocks: PublicBlock[]; fallbackTitle: string }) {
  const visible = prepare(blocks, false);
  const firstHeroId = visible.find((block) => block.type === "hero")?.id ?? null;
  const context: Context = { home: true, firstHeroId };
  return (
    <div className="pb-2">
      {firstHeroId === null && <h1 className="sr-only">{fallbackTitle}</h1>}
      {visible.map((block, index) => {
        const bleed = block.type === "hero" || (block.type === "image" && block.config.width === "full");
        const width = block.type === "image" && block.config.width === "wide" ? "" : "max-w-4xl";
        return (
          <div key={block.id} data-block-type={block.type} className={bleed ? "@container" : `container-page ${index === 0 ? "pt-8" : block.type === "button" ? "pt-6" : "pt-12"}`}>
            {bleed ? (
              <Block block={block} context={context} />
            ) : (
              <div className={`@container mx-auto ${width}`}>
                <Block block={block} context={context} />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
