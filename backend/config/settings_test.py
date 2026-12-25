"""pytest 전용 설정. 개인 .env 를 읽지 않고, 비밀번호 해시만 빠른 것으로 바꾼다."""

import os

os.environ["YCH_ENV_FILE"] = ""

from config.settings import *  # noqa: F403

# 운영용 비밀번호 해시는 일부러 느리다. 계정을 수백 번 만드는 테스트에서는 빠른 해시를 쓴다.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
