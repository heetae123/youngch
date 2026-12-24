import type { PublicSite } from "@/lib/api/types";
import { SiteLink } from "./SiteLink";

const SOCIAL = [
  ["youtube", "유튜브"],
  ["instagram", "인스타그램"],
  ["blog", "블로그"],
] as const;

export function SiteFooter({ site }: { site: PublicSite }) {
  const { contact, footer, social, identity } = site;
  const rows: [string, string, string?][] = [
    ["주소", contact.address],
    ["전화", contact.phone, contact.phone ? `tel:${contact.phone.replace(/[^\d+]/g, "")}` : undefined],
    ["팩스", contact.fax],
    ["이메일", contact.email, contact.email ? `mailto:${contact.email}` : undefined],
    ["사무실 시간", contact.office_hours],
  ];
  const socials = SOCIAL.filter(([key]) => /^https?:\/\//i.test(social[key] ?? ""));
  const linkClass = "tap inline-flex items-center underline-offset-4 hover:underline";
  return (
    <footer className="mt-12 border-t border-line bg-soft">
      <div className="container-page grid gap-8 py-10 md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div>
          <p className="font-heading text-xl font-bold text-primary">{identity.name}</p>
          {identity.tagline && <p className="mt-1">{identity.tagline}</p>}
          <dl className="mt-4 space-y-1">
            {rows
              .filter(([, value]) => value)
              .map(([label, value, href]) => (
                <div key={label} className="flex gap-3">
                  <dt className="w-24 shrink-0 font-semibold">{label}</dt>
                  <dd className="min-w-0">
                    {href ? (
                      <a href={href} className={`${linkClass} -my-2 text-primary underline`}>
                        {value}
                      </a>
                    ) : (
                      value
                    )}
                  </dd>
                </div>
              ))}
          </dl>
        </div>
        {(footer.links.length > 0 || socials.length > 0) && (
          <nav aria-label="바닥글 바로가기">
            <p className="font-bold">바로가기</p>
            <ul className="mt-2 grid grid-cols-2 gap-x-4">
              {footer.links.map((link) => (
                <li key={`${link.href}-${link.label}`}>
                  <SiteLink href={link.href} className={linkClass}>
                    {link.label}
                  </SiteLink>
                </li>
              ))}
              {socials.map(([key, label]) => (
                <li key={key}>
                  <SiteLink href={social[key]} newTab className={linkClass}>
                    {label}
                  </SiteLink>
                </li>
              ))}
            </ul>
          </nav>
        )}
      </div>
      <div className="border-t border-line">
        <div className="container-page flex flex-wrap items-center justify-between gap-x-4 py-2 text-base">
          <p>{footer.copyright}</p>
          <SiteLink href="/cms" reload rel="nofollow" className={linkClass}>
            관리자
          </SiteLink>
        </div>
      </div>
    </footer>
  );
}
