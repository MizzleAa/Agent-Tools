"""HTTPS 인증서 목록 — 한 번만 읽어 같이 쓴다.

httpx.Client 를 새로 만들 때마다 인증서 목록을 다시 읽는데, PC 에 따라 0.3초쯤 걸린다 (이미지 10장이면 3초, 문서 500쪽이면 2분).
"""
import ssl
from functools import lru_cache

import httpx


@lru_cache(maxsize=1)
def _context() -> ssl.SSLContext:
    return httpx.create_ssl_context()


def verify(on: bool) -> ssl.SSLContext | bool:
    """httpx 의 verify 에 넘길 값: 확인하면 같이 쓰는 인증서 목록, 끄면(사내 자체 서명) False."""
    return _context() if on else False
