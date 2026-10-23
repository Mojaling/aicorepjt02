"""검증 4.7 비기능 요구사항 중 코드로 확인할 수 있는 것 (NF2003·NF2005·NF2006·NF2007).

    python tests/check_security.py

키 값은 출력하지 않는다. 프로젝트 파일 안에 .env 의 키 값과 같은 문자열이 있는지만 센다.
"""
import os
import re

from _common import ROOT, check, summary

from config import gms_key

SKIP_DIRS = {".venv", ".git", "__pycache__", "data", "tmp", "교육생배포용", "영화도메인_데이터_배포용"}
TEXT_EXT = {".py", ".md", ".yaml", ".yml", ".json", ".txt", ".toml", ".cfg", ".html", ".example"}

key = gms_key()
hits = []
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
    for name in filenames:
        p = os.path.join(dirpath, name)
        if name == ".env" or os.path.splitext(name)[1] not in TEXT_EXT:
            continue
        with open(p, encoding="utf-8", errors="ignore") as f:
            if key in f.read():
                hits.append(os.path.relpath(p, ROOT))
check("소스·문서에 API 키가 없음 (NF2003)", not hits, ", ".join(hits) or "0건")
gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
check(".env 가 .gitignore 에 있음 (NF2003)", re.search(r"^\.env$", gitignore, re.M) is not None)
example = ROOT / "교육생배포용/streamlit_lab/.env.example"
if example.exists():
    check("실습 견본 .env.example 에 키 값이 비어 있음", "GMS_KEY=\n" in example.read_text(encoding="utf-8") + "\n")

modules = ["data_prep/eips.py", "data_prep/sources.py", "data_prep/collect.py", "vectorstore/store.py",
           "rag/prompts.py", "rag/graph.py", "rag/citations.py", "services/compare.py", "services/explore.py", "app.py"]
check("수집·색인·검색·생성·UI 모듈 분리 (NF2005)", all((ROOT / m).exists() for m in modules), " · ".join(modules))

sources = (ROOT / "data_prep/sources.py").read_text(encoding="utf-8")
check("외부 호출 간격·재시도 규칙 (NF2006)", "MIN_INTERVAL = 1.0" in sources and "Retry-After" in sources)
contact = os.environ.get("CONTACT_EMAIL", "").strip()
check("User-Agent 연락처 (NF2006)", bool(contact) or None, "설정됨" if contact else ".env 의 CONTACT_EMAIL 이 비어 있음")
check("출처별 이용 조건 기록 (NF2007)", all(x in sources for x in ("CC0-1.0", "CC-BY-4.0", "CC-BY-NC-SA-3.0")))

summary()
