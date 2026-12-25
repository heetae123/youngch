import type { Metadata } from "next";

import { HomeBlocks } from "@/components/blocks/BlockRenderer";
import { MenuLink } from "@/components/site/MenuLink";
import type { MenuNode } from "@/lib/api/types";
import { getHome, getMenus, getSite } from "@/lib/site/data";
import { seoMetadata } from "@/lib/site/metadata";

export async function generateMetadata(): Promise<Metadata> {
  const [site, page] = await Promise.all([getSite(), getHome().catch(() => null)]);
  if (!page) return {};
  // 홈의 페이지 제목("홈")은 문서 제목으로 쓰지 않는다.
  const title = page.seo.title === page.title ? site.seo.default_title : page.seo.title;
  return seoMetadata(page.seo, site, { title, canonical: "/" });
}

const own = (node: MenuNode): MenuNode[] => (node.href ? [{ ...node, label: node.children.length ? `${node.label} 처음` : node.label }] : []);

/** 대메뉴 하나에서 갈 수 있는 곳 전부. 묶음 아래 항목에는 묶음 이름을 앞에 붙인다. */
function links(top: MenuNode): MenuNode[] {
  return [...own(top), ...top.children.flatMap((child) => [...own(child), ...child.children.map((leaf) => ({ ...leaf, label: `${child.label} ${leaf.label}` }))])];
}

export default async function HomePage() {
  const [site, page] = await Promise.all([getSite(), getHome()]);
  if (page) return <HomeBlocks blocks={page.blocks} fallbackTitle={site.identity.name} />;

  const menus = await getMenus();
  return (
    <div className="container-page py-12">
      <h1 className="text-3xl font-bold text-primary">{site.identity.name}</h1>
      <p className="mt-3">홈 화면을 준비하고 있습니다.{menus.length ? " 아래 메뉴에서 필요한 내용을 찾아 주세요." : ""}</p>
      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {menus.map((top) => (
          <section key={top.id} className="rounded-card border border-line bg-surface p-3">
            {top.children.length ? <h2 className="px-3 py-1 text-lg font-bold">{top.label}</h2> : null}
            <ul>
              {links(top).map((node) => (
                <li key={node.id}>
                  <MenuLink node={node} />
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
