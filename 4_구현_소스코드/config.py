"""config.yaml 과 .env 를 읽는다. 키 값은 어디에도 출력하지 않는다."""
import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent

load_dotenv(ROOT / ".env")


class MissingKeyError(RuntimeError):
    """GMS_KEY 가 없을 때. 화면에서는 안내 문구로 바꿔 보여 준다. (F2012)"""


@lru_cache
def settings() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def gms_key() -> str:
    key = os.environ.get("GMS_KEY", "").strip()
    if not key:
        raise MissingKeyError("GMS_KEY가 설정되지 않았습니다. 프로젝트 폴더의 .env 파일을 확인하세요.")
    return key


def path(relative: str) -> Path:
    return ROOT / relative


def chroma_dir() -> Path:
    """Chroma 로컬 저장소 위치.

    Windows 에서 Chroma 의 벡터 색인 라이브러리는 한글 등 ASCII 밖 문자가 든 경로에 색인 파일을 쓰지 못한다.
    색인이 일정 크기(약 1,000건)를 넘어 디스크에 저장하는 순간부터 다시 열 수 없게 된다(2026-10-22 확인).
    그래서 .env 의 CHROMA_DIR 을 먼저 쓰고, 없으면 설정 경로를 쓰되 ASCII 가 아니면 %LOCALAPPDATA% 아래로 옮긴다.
    """
    configured = os.environ.get("CHROMA_DIR", "").strip()
    if configured:
        return Path(configured)
    default = path(settings()["vectorstore"]["persist_dir"])
    if str(default).isascii():
        return default
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "eip-explorer" / "chroma"
