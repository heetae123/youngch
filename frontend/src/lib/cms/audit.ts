import type { AuditEntry } from "@/lib/api/types";
import { SITE_SETTING_LABEL } from "@/lib/copy";

/** 누가 했는지. 로그인에 실패한 기록은 입력한 아이디를, 서버에서 실행한 명령은 "시스템"을 보여 준다. */
export function actorName(entry: AuditEntry): string {
  if (entry.actor) return entry.actor.name;
  const tried = entry.action === "auth.login_failed" ? entry.summary.username : null;
  return typeof tried === "string" && tried ? tried : "시스템";
}

/** 무엇을 바꿨는지. 내부 이름으로 기록된 대상은 화면 이름으로 바꾼다. */
export function targetName(entry: AuditEntry): string {
  if (entry.resource_type === "themesetting") return "테마(색·글꼴)";
  if (entry.resource_type === "sitesetting") return SITE_SETTING_LABEL[entry.resource_label] ?? "사이트 설정";
  if (entry.resource_type === "urlredirect") return entry.resource_label.replace(/ -> 410$/, " → 삭제됨").replace(" -> ", " → ");
  if (entry.resource_type === "backupcatalog") return `백업 ${entry.resource_id}번`;
  return entry.resource_label;
}
