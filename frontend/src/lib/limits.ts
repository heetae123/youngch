/**
 * 서버와 같아야 하는 검색어 길이(backend/apps/seo/services.py).
 * 값이 어긋나면 백엔드 테스트(apps/core/tests/test_frontend_copies.py)가 실패한다.
 */
export const SEARCH_MIN = 2;
export const SEARCH_MAX = 100;
