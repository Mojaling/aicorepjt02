"""두 표준 비교 검증 (F2010). 기준: docs/요구사항_기준표.md

    python tests/check_compare.py

① 의존 관계 계산, ② 좁은 비교 질문의 칸 표시가 기준표와 같은지, ③ 넓은 비교 질문에서 기준 근거가 몇 개 검색·인용되는지 본다.
비교 질문은 이미 수집한 질문이면 수집을 건너뛴다.
"""
import re

from _common import check, summary
from _reference import ROWS

from rag.citations import cited_sources, invalid_citations
from rag.graph import ask
from services.compare import collect_both, relations


def run(question: str) -> dict:
    runs = collect_both("721", "1155", question)
    return ask(["721", "1155"], question, queries={r["eip_id"]: r["queries"] for r in runs})


def table_rows(answer: str) -> list[list[str]]:
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in answer.splitlines() if line.strip().startswith("|")]
    return [r for r in rows[2:] if len(r) >= 3]


def label(cell: str) -> str:
    plain = cell.replace("*", "").strip()
    return next((x for x in ("조건부 필수", "필수", "선택", "확인되지 않음") if plain.startswith(x)), "?")


rel = relations("721", "1155")
check("의존 관계: 둘 다 ERC-165 를 요구", rel["shared_requires"] == ["165"])
check("의존 관계: 두 표준을 함께 요구하는 Final·Review 표준", len(rel["required_by_both"]) == 17, f"{len(rel['required_by_both'])}개")

# 좁은 질문: 일괄 전송
r = run("여러 토큰을 한 번에 보내는 기능은 두 표준에서 어떻게 다른가요?")
batch = [row for row in table_rows(r["answer"]) if re.search(r"한 번에|일괄|배치|batch", row[0], re.I)]
cells = (label(batch[0][1]), label(batch[0][2])) if batch else ("?", "?")
check("일괄 전송 행: ERC-721 확인되지 않음 · ERC-1155 필수 (기준표와 같음)", cells == ("확인되지 않음", "필수"),
      f"표시 {cells} · 목록에 없는 인용 번호 {sorted(invalid_citations(r['answer'], r['sources'])) or '없음'}")
print(r["answer"], "\n")

# 넓은 질문: 기준 근거 범위
r = run("NFT를 발행할 때 두 표준에서 반드시 구현해야 하는 것과 선택 사항을 비교해 줘")
used = cited_sources(r["answer"], r["sources"])
found = cited = total = 0
for name, p721, p1155 in ROWS:
    for eip, pattern in (("721", p721), ("1155", p1155)):
        if pattern is None:
            continue
        total += 1
        found += any(s["eip_id"] == eip and re.search(pattern, s["text"]) for s in r["sources"])
        cited += any(re.search(pattern, s["text"]) for s in used)
# 행 이름은 실행마다 달라진다(기본 인터페이스 · 표준 인터페이스 구현 · 핵심 인터페이스 등)
basic = [row for row in table_rows(r["answer"]) if re.search(r"(기본|표준|핵심).*인터페이스", row[0])]
check("넓은 질문: 기본 인터페이스 행이 양쪽 모두 필수", bool(basic) and (label(basic[0][1]), label(basic[0][2])) == ("필수", "필수"),
      f"{(label(basic[0][1]), label(basic[0][2])) if basic else '행 없음'}")
check("넓은 질문: 기준 근거 검색·인용 범위", None, f"기준 근거 {total}개 중 검색 {found}개 · 인용 {cited}개")
print(r["answer"])

summary()
