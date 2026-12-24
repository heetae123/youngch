"use client";

import { RefreshCw } from "lucide-react";
import { useState } from "react";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, EmptyState } from "@/components/ui/Feedback";
import { Pagination } from "@/components/ui/Pagination";
import { adminApi } from "@/lib/api/client";
import type { BackupEntry, OpsStatus, Paginated } from "@/lib/api/types";
import { BACKUP_KIND_LABEL, BACKUP_VERIFY_LABEL, ENVIRONMENT_LABEL } from "@/lib/copy";
import { hasCap, useSession } from "@/lib/cms/session";
import { formatBytes, formatDateTime } from "@/lib/format";

import { Cell, ListHeader, Loadable, NoPermission, Note, useLoad } from "./shared";

const COLUMNS = "xl:grid-cols-[4rem_8rem_minmax(0,1fr)_6rem_11rem]";
const verifyTone = { passed: "success", failed: "danger", pending: "warn" } as const;

function Tile({ label, value, help, tone }: { label: string; value: string; help?: string; tone?: "ok" | "warn" | "bad" }) {
  const color = tone === "ok" ? "text-success" : tone === "warn" ? "text-warn" : tone === "bad" ? "text-danger" : "text-ink";
  return (
    <div className={`rounded-xl border bg-surface px-4 py-3 ${tone === "bad" ? "border-danger/40" : tone === "warn" ? "border-warn/40" : "border-line"}`}>
      <dt className="text-sm font-semibold text-muted">{label}</dt>
      <dd className={`text-xl font-bold ${color}`}>{value}</dd>
      {help ? <dd className="text-sm text-muted">{help}</dd> : null}
    </div>
  );
}

function BackupTile({ label, entry }: { label: string; entry: BackupEntry | null }) {
  if (!entry) return <Tile label={label} value="백업한 적 없음" help="아래 '백업 방법'을 보고 시스템 담당자에게 요청해 주세요." tone="bad" />;
  return (
    <Tile
      label={label}
      value={formatDateTime(entry.created_at)}
      help={BACKUP_VERIFY_LABEL[entry.verify_status] ?? "상태 확인 필요"}
      tone={entry.verify_status === "passed" ? "ok" : entry.verify_status === "failed" ? "bad" : "warn"}
    />
  );
}

function Status({ status }: { status: OpsStatus }) {
  const never = !status.last_backup.db || !status.last_backup.media;
  return (
    <div className="flex flex-col gap-3">
      {never ? <Note tone="danger">아직 백업한 적이 없는 자료가 있습니다. 문제가 생기면 되살릴 수 없으니 백업을 먼저 해 주세요.</Note> : null}
      {status.pending_migrations ? <Note tone="warn">아직 적용하지 않은 데이터베이스 변경이 있습니다. 시스템 담당자에게 알려 주세요.</Note> : null}
      <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile label="지금 보고 있는 환경" value={ENVIRONMENT_LABEL[status.environment] ?? "확인 필요"} />
        <Tile label="데이터베이스" value={status.db_ok ? "정상" : "연결 안 됨"} tone={status.db_ok ? "ok" : "bad"} />
        <Tile label="파일 저장소" value={status.storage_ok ? "정상" : "문제 있음"} tone={status.storage_ok ? "ok" : "bad"} />
        <Tile label="적용 안 된 데이터베이스 변경" value={status.pending_migrations ? "있음" : "없음"} tone={status.pending_migrations ? "warn" : "ok"} />
        <Tile label="올린 사진·파일" value={`${status.media.count.toLocaleString("ko-KR")}개`} help={`모두 ${formatBytes(status.media.bytes)}`} />
        <BackupTile label="마지막 데이터베이스 백업" entry={status.last_backup.db} />
        <BackupTile label="마지막 사진·파일 백업" entry={status.last_backup.media} />
      </dl>
    </div>
  );
}

function Command({ children }: { children: string }) {
  return <code className="mt-1 block whitespace-pre-wrap break-words rounded-lg bg-soft px-3 py-2 font-[ui-monospace,Consolas,'Malgun_Gothic',monospace] text-sm">{children}</code>;
}

function Help() {
  return (
    <Card title="백업 방법">
      <p>안전을 위해 이 화면에는 백업 버튼이 없습니다. 시스템 담당자가 서버의 backend 폴더에서 아래 명령을 실행합니다.</p>
      <ol className="mt-3 flex list-decimal flex-col gap-3 pl-5">
        <li>
          데이터베이스와 사진·파일을 모두 백업
          <Command>uv run python manage.py backup_create --kind all</Command>
        </li>
        <li>
          백업이 실제로 되살아나는지 확인 (아래 표의 번호를 넣습니다)
          <Command>{"uv run python manage.py backup_verify <번호>"}</Command>
        </li>
        <li>
          되살리기 — <strong className="text-danger">지금 자료를 백업 내용으로 덮어쓰므로</strong> 꼭 필요할 때만
          <Command>{"uv run python manage.py backup_restore <번호> --confirm"}</Command>
        </li>
      </ol>
      <p className="mt-3 text-muted">
        얼마나 자주 백업할지(잃어도 되는 최대 기간, RPO)와 문제가 생겼을 때 얼마 안에 되살릴지(RTO)는 아직 교회의 승인을 기다리고 있습니다(결정 항목 D12).
      </p>
    </Card>
  );
}

function OpsBody() {
  const [page, setPage] = useState(1);
  const status = useLoad("ops-status", () => adminApi.get<OpsStatus>("/ops/status"));
  const backups = useLoad(`ops-backups:${page}`, () => adminApi.get<Paginated<BackupEntry>>("/ops/backups", { page }));
  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <Button
          icon={<RefreshCw className="size-4" aria-hidden />}
          busy={status.loading || backups.loading}
          onClick={() => {
            status.reload();
            backups.reload();
          }}
        >
          새로 고침
        </Button>
      </div>
      <Loadable state={status}>{(data) => <Status status={data} />}</Loadable>
      <h2 className="font-sans text-lg font-bold">백업 목록</h2>
      <Loadable state={backups}>
        {(data) =>
          data.results.length === 0 ? (
            <EmptyState title="아직 백업이 없습니다" description="아래 '백업 방법'에 따라 첫 백업을 만들어 주세요." />
          ) : (
            <>
              <div className="overflow-hidden rounded-xl border border-line bg-surface">
                <ListHeader columns={COLUMNS} labels={["번호", "종류", "만든 시각", "크기", "복원 확인"]} />
                <ul className="divide-y divide-line">
                  {data.results.map((entry) => (
                    <li key={entry.id} className={`flex flex-col gap-2 px-4 py-3 xl:grid xl:items-center xl:gap-3 ${COLUMNS}`}>
                      <Cell label="번호">
                        <p className="font-bold">{entry.id}</p>
                      </Cell>
                      <Cell label="종류">
                        <p>{BACKUP_KIND_LABEL[entry.kind] ?? "기타"}</p>
                      </Cell>
                      <Cell label="만든 시각">
                        <p>{formatDateTime(entry.created_at)}</p>
                        {entry.note ? <p className="text-sm text-muted">{entry.note}</p> : null}
                      </Cell>
                      <Cell label="크기">
                        <p>{formatBytes(entry.size)}</p>
                      </Cell>
                      <Cell label="복원 확인">
                        <Badge tone={verifyTone[entry.verify_status] ?? "warn"}>{BACKUP_VERIFY_LABEL[entry.verify_status] ?? "상태 확인 필요"}</Badge>
                        {entry.verified_at ? <p className="text-sm text-muted">{formatDateTime(entry.verified_at)}</p> : null}
                      </Cell>
                    </li>
                  ))}
                </ul>
              </div>
              <Pagination page={data.page} totalPages={data.total_pages} onChange={setPage} />
            </>
          )
        }
      </Loadable>
      <Help />
    </div>
  );
}

export function OpsView() {
  const { me } = useSession();
  return (
    <>
      <CmsPageHeader title="운영·백업" description="홈페이지 서버 상태와 백업 현황을 확인합니다." />
      {hasCap(me, "ops.manage") ? <OpsBody /> : <NoPermission />}
    </>
  );
}
