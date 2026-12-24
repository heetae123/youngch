import { ExternalLink, UserRound } from "lucide-react";

import { asset, BlockHeading, list, str, type BlockProps } from "./shared";

export function WorshipScheduleBlock({ block }: BlockProps) {
  const items = list<{ name: string; time: string; place: string; note?: string }>(block.config.items);
  if (items.length === 0) return null;
  const hasNote = items.some((item) => item.note);
  const cell = "block @2xl:table-cell @2xl:border-b @2xl:border-line @2xl:px-4 @2xl:py-3 @2xl:align-middle";
  const label = "inline-block w-14 text-base font-semibold text-accent @2xl:hidden";
  return (
    <div>
      <BlockHeading>{str(block.config.heading)}</BlockHeading>
      {/* 좁은 폭에서는 행을 카드로 다시 쌓는다(가로 스크롤 없음) */}
      <table role="table" className="block w-full border-collapse text-left @2xl:table">
        <caption className="sr-only">{str(block.config.heading) || "예배 안내"}</caption>
        <thead role="rowgroup" className="sr-only @2xl:not-sr-only @2xl:table-header-group">
          <tr role="row" className="@2xl:table-row">
            {["예배", "시간", "장소", ...(hasNote ? ["비고"] : [])].map((head) => (
              <th key={head} role="columnheader" scope="col" className="bg-soft px-4 py-2 font-semibold @2xl:border-b @2xl:border-primary">
                {head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody role="rowgroup" className="grid gap-3 @2xl:table-row-group">
          {items.map((item, index) => (
            <tr role="row" key={`${item.name}-${index}`} className="block rounded-card border border-line bg-surface p-4 @2xl:table-row @2xl:rounded-none">
              <th role="rowheader" scope="row" className={`${cell} mb-1 font-heading text-lg font-bold text-primary`}>
                {item.name}
              </th>
              <td role="cell" className={cell}>
                <span className={label}>시간</span>
                <span className="font-semibold">{item.time}</span>
              </td>
              <td role="cell" className={cell}>
                <span className={label}>장소</span>
                {item.place}
              </td>
              {hasNote && (
                <td role="cell" className={`${cell} ${item.note ? "" : "hidden @2xl:table-cell"}`}>
                  {item.note && <span className={label}>비고</span>}
                  {item.note}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PeopleBlock({ block }: BlockProps) {
  const items = list<{ name: string; role: string; asset_id?: string; description?: string }>(block.config.items);
  if (items.length === 0) return null;
  return (
    <div>
      <BlockHeading>{str(block.config.heading)}</BlockHeading>
      <ul className="grid gap-3 @xl:grid-cols-2 @3xl:grid-cols-3">
        {items.map((person, index) => {
          const photo = asset(block, person.asset_id);
          const initial = person.name?.trim().charAt(0) ?? "";
          return (
            <li key={`${person.name}-${index}`} className="flex min-w-0 items-center gap-4 rounded-card border border-line bg-surface p-4">
              {photo ? (
                <img src={photo.url} alt={photo.alt || `${person.name} 사진`} width={photo.width ?? 80} height={photo.height ?? 80} loading="lazy" className="size-20 shrink-0 rounded-full object-cover" />
              ) : (
                <span aria-hidden className="flex size-16 shrink-0 items-center justify-center rounded-full bg-soft font-heading text-2xl font-bold text-primary">
                  {/\p{L}/u.test(initial) ? initial : <UserRound className="size-7" />}
                </span>
              )}
              <div className="min-w-0">
                <p className="text-base font-semibold text-accent">{person.role}</p>
                <p className="font-heading text-lg font-bold">{person.name}</p>
                {person.description && <p className="text-base leading-relaxed">{person.description}</p>}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function HistoryBlock({ block }: BlockProps) {
  const sign = block.config.order === "desc" ? -1 : 1;
  const items = list<{ year: number; month?: number; text: string }>(block.config.items)
    .slice()
    .sort((a, b) => sign * (Number(a.year) - Number(b.year) || Number(a.month ?? 0) - Number(b.month ?? 0)));
  if (items.length === 0) return null;
  return (
    <div>
      <BlockHeading>{str(block.config.heading)}</BlockHeading>
      <ol className="ml-2 border-l-2 border-line">
        {items.map((item, index) => (
          <li key={index} className="relative pb-6 pl-6 last:pb-0">
            <span aria-hidden className="absolute -left-[7px] top-2.5 size-3 rounded-full bg-accent" />
            <p className="font-heading text-lg font-bold text-primary">
              {item.year}년{item.month ? ` ${item.month}월` : ""}
            </p>
            <p>{item.text}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function MapBlock({ block }: BlockProps) {
  const address = str(block.config.address);
  const phone = str(block.config.phone);
  const mapUrl = str(block.config.map_url);
  const transport = list<{ label: string; text: string }>(block.config.transport);
  return (
    <div className="rounded-card border border-line bg-surface p-5">
      <dl className="space-y-4">
        <div>
          <dt className="font-bold text-accent">주소</dt>
          <dd className="text-lg font-semibold">{address}</dd>
        </div>
        {phone && (
          <div>
            <dt className="font-bold text-accent">전화</dt>
            <dd>
              <a href={`tel:${phone.replace(/[^\d+]/g, "")}`} className="tap inline-flex items-center font-semibold text-primary underline underline-offset-4">
                {phone}
              </a>
            </dd>
          </div>
        )}
        {transport.map((item, index) => (
          <div key={index}>
            <dt className="font-bold text-accent">{item.label}</dt>
            <dd>{item.text}</dd>
          </div>
        ))}
      </dl>
      {/^https:\/\//i.test(mapUrl) && (
        <a href={mapUrl} target="_blank" rel="noopener noreferrer" className="tap mt-5 inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-6 font-semibold text-white hover:bg-primary-strong">
          지도 열기
          <ExternalLink className="size-5" aria-hidden />
          <span className="sr-only"> (새 창)</span>
        </a>
      )}
    </div>
  );
}
