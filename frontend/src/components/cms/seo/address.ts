/** 사용자가 붙여 넣은 주소(전체 URL 또는 경로)를 경로와 ? 뒤 조건으로 나눈다. */
export interface ParsedAddress {
  path: string;
  query: string;
  /** 전체 주소를 붙여 넣은 경우 떼어 낸 도메인 */
  host: string;
}

function readable(value: string): string {
  try {
    return decodeURI(value);
  } catch {
    return value;
  }
}

export function parseAddress(raw: string): ParsedAddress | null {
  let value = raw.trim();
  if (!value) return null;
  let host = "";
  const full = /^(?:[a-z][a-z0-9+.-]*:)?\/\/([^/?#]*)(.*)$/i.exec(value);
  const bare = /^((?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?)([/?].*)?$/i.exec(value);
  if (full) {
    host = full[1];
    value = full[2];
  } else if (bare && !value.startsWith("/")) {
    host = bare[1];
    value = bare[2] ?? "";
  }
  value = value.split("#")[0];
  const mark = value.indexOf("?");
  let path = readable(mark < 0 ? value : value.slice(0, mark));
  const query = mark < 0 ? "" : value.slice(mark + 1);
  if (!path.startsWith("/")) path = `/${path}`;
  return { path, query, host };
}

export function joinAddress(path: string, query: string): string {
  return query ? `${path}?${query}` : path;
}
