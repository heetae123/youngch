"""악성 코드 검사 연결 지점 (P08)."""

from __future__ import annotations

from django.core.files.base import File

from .validation import ValidatedUpload


def scan_upload(file: File, validated: ValidatedUpload) -> None:
    """업로드 파일 악성 코드 검사 훅. 현재는 아무것도 하지 않는다(no-op).

    악성 콘텐츠 검사 정책(도구·격리·보존)은 P08 에서 아직 승인되지 않았다. 정책이 정해지면
    여기에서 검사기(예: ClamAV)를 호출하고, 감염 파일은 rest_framework ValidationError 를 던져
    저장 전에 거부한다. 호출 위치는 services.store_upload 의 검증 직후·저장 직전이다.
    파일을 읽었다면 호출자가 다시 처음부터 읽을 수 있도록 seek(0) 해 둔다.
    """
    return None
