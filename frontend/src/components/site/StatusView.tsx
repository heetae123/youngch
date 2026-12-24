import { getMenus, getSite } from "@/lib/site/data";
import { firstHref } from "@/lib/site/menu";
import { SiteLink } from "./SiteLink";

/** 접근 제한·없음·삭제 안내. 항상 탈출구(홈·메뉴·검색·연락처)를 준다. */
export async function StatusView({ title, body, subject }: { title: string; body: string; subject?: string }) {
  const [site, menus] = await Promise.all([getSite(), getMenus()]);
  const { phone, office_hours: hours } = site.contact;
  return (
    <div className="container-page py-10 md:py-16">
      <div className="mx-auto max-w-content text-center">
        {subject && <p className="mb-2 font-semibold text-accent">{subject}</p>}
        <h1 className="font-heading text-[1.75rem] font-bold text-primary md:text-4xl">{title}</h1>
        <p className="mt-4">{body}</p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <SiteLink href="/" className="tap inline-flex min-h-12 items-center rounded-lg bg-primary px-6 font-semibold text-white hover:bg-primary-strong">
            홈으로
          </SiteLink>
          <SiteLink href="/search" className="tap inline-flex min-h-12 items-center rounded-lg border border-primary bg-surface px-6 font-semibold text-primary hover:bg-soft">
            검색하기
          </SiteLink>
        </div>
        {menus.length > 0 && (
          <nav aria-label="주요 메뉴" className="mt-10">
            <h2 className="text-xl font-bold">주요 메뉴</h2>
            <ul className="mt-3 flex flex-wrap justify-center gap-2">
              {menus.map((menu) => {
                const href = firstHref(menu);
                return href ? (
                  <li key={menu.id} className="w-[calc(50%-0.25rem)] sm:w-[calc(33.333%-0.4rem)]">
                    <SiteLink href={href} className="tap flex min-h-12 items-center justify-center rounded-lg border border-line bg-surface px-3 font-semibold hover:bg-soft">
                      {menu.label}
                    </SiteLink>
                  </li>
                ) : null;
              })}
            </ul>
          </nav>
        )}
        {(phone || hours) && (
          <p className="mt-10 rounded-card bg-soft px-4 py-4">
            교회 사무실
            {phone && (
              <>
                {" "}
                <a href={`tel:${phone.replace(/[^\d+]/g, "")}`} className="tap inline-flex items-center font-semibold text-primary underline underline-offset-4">
                  {phone}
                </a>
              </>
            )}
            {hours && <span className="block text-base">{hours}</span>}
          </p>
        )}
      </div>
    </div>
  );
}
