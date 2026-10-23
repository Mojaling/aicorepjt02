"""검증 스크립트 공통: 프로젝트 루트를 import 경로에 넣고, 결과를 [통과]/[실패]/[참고]로 출력한다.

검증 스크립트는 색인을 쓰거나 읽으므로 앱(streamlit)을 끈 상태에서 실행한다.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_results: list[tuple[str, bool | None]] = []


def check(name: str, ok: bool | None, detail: str = "") -> None:
    """ok: True 통과, False 실패, None 참고(판정 없이 값만 기록)."""
    _results.append((name, ok))
    mark = {True: "통과", False: "실패", None: "참고"}[ok]
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""), flush=True)


def summary() -> None:
    passed = sum(1 for _, ok in _results if ok is True)
    failed = sum(1 for _, ok in _results if ok is False)
    print(f"\n통과 {passed} · 실패 {failed} · 참고 {len(_results) - passed - failed}")
