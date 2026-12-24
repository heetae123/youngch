import { SiteLink } from "@/components/site/SiteLink";
import { asset, str, type BlockProps } from "./shared";

const HEIGHT: Record<string, string> = { sm: "min-h-52", md: "min-h-72 @3xl:min-h-80", lg: "min-h-[22rem] @3xl:min-h-[28rem]" };

export function HeroBlock({ block, asH1, eager, bleed }: BlockProps & { asH1: boolean; eager: boolean; bleed: boolean }) {
  const config = block.config;
  const image = asset(block, config.asset_id);
  const overlay = str(config.overlay) || "none";
  const center = config.align === "center";
  const link = config.link as { label?: string; href?: string } | undefined;
  const Heading = asH1 ? "h1" : "h2";

  // 이미지 없음: 주색 바탕. dark: 흰 글자, light: 밝은 막 위 진한 글자, none: 글자를 불투명 판 위에 올린다.
  const onDark = !image || overlay === "dark";
  const panel = image && overlay === "none" ? "rounded-card bg-surface/95 p-5 shadow" : "";

  return (
    <div className={`relative isolate flex items-center overflow-hidden ${HEIGHT[str(config.height)] ?? HEIGHT.md} ${bleed ? "" : "rounded-card"} ${image ? "bg-soft" : "bg-primary"}`}>
      {image && (
        <img src={image.url} alt={image.alt || ""} width={image.width ?? undefined} height={image.height ?? undefined} loading={eager ? "eager" : "lazy"} fetchPriority={eager ? "high" : undefined} className="absolute inset-0 -z-20 size-full object-cover" />
      )}
      {image && overlay !== "none" && <div aria-hidden className={`absolute inset-0 -z-10 ${overlay === "dark" ? "bg-black/55" : "bg-surface/80"}`} />}
      <div className={`${bleed ? "container-page" : "w-full px-5"} py-10`}>
        <div className={`flex flex-col gap-4 ${center ? "items-center text-center" : "items-start"}`}>
          <div className={`${panel} max-w-2xl`}>
            <Heading className={`font-heading text-[1.85rem] font-bold leading-snug @3xl:text-5xl @3xl:leading-tight ${onDark ? "text-white" : "text-ink"}`}>{str(config.title)}</Heading>
            {str(config.subtitle) && <p className={`mt-3 text-lg @3xl:text-xl ${onDark ? "text-white" : "text-ink"}`}>{str(config.subtitle)}</p>}
          </div>
          {link?.href && link.label && (
            <SiteLink href={link.href} className={`tap inline-flex min-h-12 items-center rounded-lg px-7 font-bold ${onDark ? "bg-surface text-primary hover:bg-soft" : "bg-primary text-white hover:bg-primary-strong"}`}>
              {link.label}
            </SiteLink>
          )}
        </div>
      </div>
    </div>
  );
}
