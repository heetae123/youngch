import { SiteLink } from "@/components/site/SiteLink";
import { youtubeEmbedUrl } from "@/lib/format";
import { asset, BlockHeading, list, Picture, str, type BlockProps } from "./shared";

export function TextBlock({ block }: BlockProps) {
  const { heading, html, align } = block.config;
  return (
    <div className={align === "center" ? "text-center [&_ol]:list-inside [&_ul]:list-inside" : ""}>
      <BlockHeading>{str(heading)}</BlockHeading>
      {/* HTML 은 서버에서 정제(sanitize_html)된 값이다 */}
      <div className="rich-text" dangerouslySetInnerHTML={{ __html: str(html) }} />
    </div>
  );
}

export function ImageBlock({ block }: BlockProps) {
  const image = asset(block, block.config.asset_id);
  if (!image) return null;
  const caption = str(block.config.caption);
  return (
    <figure className={block.config.width === "content" ? "mx-auto max-w-2xl" : ""}>
      <Picture image={image} alt={str(block.config.alt)} ratio={str(block.config.ratio)} />
      {caption && <figcaption className="mt-2 text-center text-base">{caption}</figcaption>}
    </figure>
  );
}

const COLUMNS: Record<number, string> = {
  2: "@xl:grid-cols-2",
  3: "@xl:grid-cols-2 @3xl:grid-cols-3",
  4: "grid-cols-2 @3xl:grid-cols-4",
};

export function ImageListBlock({ block }: BlockProps) {
  const items = list<{ asset_id?: string; alt?: string; caption?: string }>(block.config.items)
    .map((item) => ({ ...item, image: asset(block, item.asset_id) }))
    .filter((item) => item.image);
  if (items.length === 0) return null;
  return (
    <ul className={`grid gap-4 ${COLUMNS[Number(block.config.columns)] ?? COLUMNS[3]}`}>
      {items.map((item, index) => (
        <li key={`${item.asset_id}-${index}`} className="min-w-0">
          <figure>
            <Picture image={item.image!} alt={item.alt} ratio={str(block.config.ratio) || "4:3"} />
            {item.caption && <figcaption className="mt-1 text-center text-base">{item.caption}</figcaption>}
          </figure>
        </li>
      ))}
    </ul>
  );
}

export function VideoBlock({ block }: BlockProps) {
  const id = str(block.config.video_id);
  if (!/^[A-Za-z0-9_-]{11}$/.test(id)) return null;
  const title = str(block.config.title);
  return (
    <figure>
      <div className="aspect-video overflow-hidden rounded-card bg-soft">
        <iframe
          src={youtubeEmbedUrl(id)}
          title={title || "영상"}
          loading="lazy"
          allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
          referrerPolicy="strict-origin-when-cross-origin"
          allowFullScreen
          className="size-full border-0"
        />
      </div>
      {title && <figcaption className="mt-2 text-center text-base">{title}</figcaption>}
    </figure>
  );
}

const BUTTON: Record<string, string> = {
  primary: "bg-primary text-white hover:bg-primary-strong",
  secondary: "border border-primary bg-surface text-primary hover:bg-soft",
  link: "text-primary underline underline-offset-4 hover:bg-soft",
};

export function ButtonBlock({ block }: BlockProps) {
  const items = list<{ label: string; href: string; style?: string }>(block.config.items).filter((item) => item.href && item.label);
  if (items.length === 0) return null;
  const center = block.config.align === "center";
  return (
    <ul className={`grid gap-3 @xl:flex @xl:flex-wrap ${items.length > 1 ? "grid-cols-2" : ""} ${center ? "justify-center" : ""}`}>
      {items.map((item, index) => (
        <li key={`${item.href}-${index}`} className={items.length === 1 && center ? "text-center" : ""}>
          <SiteLink href={item.href} className={`tap flex min-h-13 items-center justify-center rounded-lg px-6 py-2 text-center font-bold @xl:inline-flex @xl:min-w-40 ${BUTTON[item.style ?? "primary"] ?? BUTTON.primary}`}>
            {item.label}
          </SiteLink>
        </li>
      ))}
    </ul>
  );
}
