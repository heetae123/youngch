"use client";

import { useRouter, useSearchParams } from "next/navigation";

import { CmsPageHeader } from "@/components/cms/CmsShell";
import { NoPermission, Tabs } from "@/components/cms/ops/shared";
import { hasCap, useSession } from "@/lib/cms/session";

import { RolesTab } from "./RolesTab";
import { UsersTab } from "./UsersTab";

export function UsersView() {
  const { me } = useSession();
  const router = useRouter();
  const tab = useSearchParams().get("tab") === "roles" ? "roles" : "users";

  return (
    <>
      <CmsPageHeader title="계정·권한" description="관리 화면에 들어올 수 있는 사람과 할 수 있는 일을 정합니다." />
      {hasCap(me, "user.manage") ? (
        <>
          <Tabs
            label="계정·권한 메뉴"
            tabs={[
              { key: "users", label: "계정" },
              { key: "roles", label: "역할" },
            ]}
            current={tab}
            onChange={(key) => router.replace(`/cms/users?tab=${key}`, { scroll: false })}
          />
          {tab === "users" ? <UsersTab /> : <RolesTab />}
        </>
      ) : (
        <NoPermission />
      )}
    </>
  );
}
