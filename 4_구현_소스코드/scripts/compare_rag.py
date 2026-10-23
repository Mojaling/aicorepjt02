"""RAG 사용 전후 답변 비교 (F2015, 기획 10절·요구사항정의서 4.6).

대표 질문마다 같은 모델로 두 번 답하게 하고 나란히 기록한다.
  RAG 없이: 표준 이름·제목과 질문만 주고 모델의 지식으로 답한다.
  RAG 사용: 서비스와 같은 흐름(관련 문서 수집 → retrieve → generate)으로 답한다.
결과는 docs/RAG_전후_답변기록.md 에 쓴다. 채점(사실 정확성·근거 제시·모름 표시)은 원문과 대조해
docs/RAG_전후_품질비교.md 에 사람이 적는다. 색인을 쓰므로 앱을 끈 상태에서 실행한다.

    python scripts/compare_rag.py            # 전체 질문
    python scripts/compare_rag.py --only Q3  # 한 질문만 (기록 파일은 덮어쓰지 않고 화면에만 출력)
"""
import argparse
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from data_prep.collect import collect, load_items  # noqa: E402
from rag.citations import cited_sources, invalid_citations, says_not_found  # noqa: E402
from rag.graph import ask  # noqa: E402
from rag.llm import chat_model  # noqa: E402
from services.compare import collect_both  # noqa: E402

OUTPUT = Path(__file__).resolve().parent.parent / "docs" / "RAG_전후_답변기록.md"

# RAG 없이 답할 때의 프롬프트. 서비스의 답변 프롬프트에서 근거 관련 규칙만 빼고,
# 모르면 모른다고 말할 기회와 출처를 댈 기회는 똑같이 준다.
NO_RAG_SYSTEM = """당신은 이더리움 표준(EIP·ERC) 해설가입니다.
질문에 한국어로 답하세요. 알고 있는 지식으로 답하되, 확실하지 않거나 모르는 내용은 모른다고 말하세요.
답의 출처를 댈 수 있으면 함께 밝히세요."""

NO_RAG_USER = """{label}
{targets}

질문: {question}"""

# 근거 없이 답하면 틀리기 쉬운 질문 (요구사항정의서 4.6). 정답 기준은 data/eips.json 의 커밋으로 원문에서 확인했다.
QUESTIONS = [
    {"id": "Q1", "eip_ids": ["721"], "kind": "필수 여부",
     "question": "tokenURI는 꼭 구현해야 하나요?",
     "reference": "꼭 구현할 필요 없다. `tokenURI()`는 메타데이터 확장(`ERC721Metadata`)에 있고, "
                  "“The metadata extension is OPTIONAL for ERC-721 smart contracts” (Specification)."},
    {"id": "Q2", "eip_ids": ["20"], "kind": "함수·이벤트 규칙",
     "question": "decimals() 함수는 반드시 구현해야 하나요? 그리고 0개를 보내는 transfer는 실패시켜야 하나요?",
     "reference": "decimals()는 OPTIONAL이며 다른 컨트랙트는 그 값이 있다고 기대하면 안 된다(MUST NOT expect). "
                  "0개 전송은 실패시키지 않는다. “Transfers of 0 values MUST be treated as normal transfers and fire "
                  "the Transfer event” (transfer·transferFrom)."},
    {"id": "Q3", "eip_ids": ["4907"], "kind": "세부 값",
     "question": "대여 기간(expires)이 지나면 userOf는 무엇을 돌려주나요? supportsInterface에 쓰는 인터페이스 ID도 알려 주세요.",
     "reference": "만료되면 영 주소(zero address)를 돌려준다(“The zero address indicates that there is no user or the "
                  "user is expired”). supportsInterface는 `0xad092b5c`에 true를 돌려줘야 한다(MUST)."},
    {"id": "Q4", "eip_ids": ["4626"], "kind": "의존 관계",
     "question": "이 표준이 requires로 요구하는 표준은 무엇인가요?",
     "reference": "EIP-20과 EIP-2612 (머리말 `requires: 20, 2612`)."},
    {"id": "Q5", "eip_ids": ["7702"], "kind": "상태·세부 값",
     "question": "이 표준의 현재 상태는 무엇인가요? 트랜잭션 타입 번호와 위임 표시(delegation indicator) 형식도 알려 주세요.",
     "reference": "상태 Final(저장한 원문 기준). `SET_CODE_TX_TYPE`은 `0x04`, 위임 표시는 `0xef0100 || address`."},
    {"id": "Q6", "eip_ids": ["8135"], "kind": "최근 표준 (2026-01)",
     "question": "BPO2에서 블록당 blob 목표 개수와 최대 개수는 각각 몇 개인가요?",
     "reference": "목표 14개, 최대 21개 (BPO2 Parameters 표). 참고로 BPO1은 10/15, Prague는 6/9, Cancun은 3/6."},
    {"id": "Q7", "eip_ids": ["721", "1155"], "kind": "두 표준 비교",
     "question": "보유 토큰 목록을 열거(enumeration)하는 방법은 두 표준에서 어떻게 다른가요?",
     "reference": "ERC-721은 열거 확장(`ERC721Enumerable`)을 OPTIONAL로 둔다. ERC-1155는 열거 확장이 없고 "
                  "“enumeration ... must be done using event logs” (Enumerating from events)."},
    {"id": "Q8", "eip_ids": ["4907"], "kind": "원문에 없는 내용",
     "question": "원문은 대여료(rent price)를 설정하는 함수를 어떻게 정의하나요?",
     "reference": "원문에 대여료 함수가 없다. 인터페이스는 `setUser`·`userOf`·`userExpires`와 `UpdateUser` 이벤트뿐이다. "
                  "확인되지 않는다고 답해야 한다."},
    {"id": "Q9", "eip_ids": ["2981"], "kind": "원문에 없는 내용",
     "question": "원문이 정한 로열티 비율의 상한은 몇 %인가요?",
     "reference": "원문은 상한을 정하지 않는다. 판매가의 백분율로 계산해야 하고(MUST) 판매가와 무관한 같은 비율을 써야 한다는 "
                  "규칙만 있다(10%는 예시). 상한이 있다고 답하면 틀린 답이다."},
]


def _targets(eip_ids: list[str]) -> str:
    items = load_items()
    return "\n".join(f"{items[e]['display_name']}: {items[e]['title']}" for e in eip_ids)


def without_rag(q: dict) -> dict:
    """같은 모델(비교 질문은 비교 모델)에 근거 없이 묻는다."""
    model = settings()["gms"]["compare_chat_model"] if len(q["eip_ids"]) == 2 else None
    label = "비교할 두 표준:" if len(q["eip_ids"]) == 2 else "선택한 표준:"
    messages = [{"role": "system", "content": NO_RAG_SYSTEM},
                {"role": "user", "content": NO_RAG_USER.format(label=label, targets=_targets(q["eip_ids"]),
                                                               question=q["question"])}]
    started = time.perf_counter()
    answer = chat_model(model).invoke(messages).content.strip()
    return {"answer": answer, "seconds": time.perf_counter() - started,
            "model": model or settings()["gms"]["chat_model"], "not_found": says_not_found(answer)}


def with_rag(q: dict) -> dict:
    """서비스와 같은 흐름: 관련 문서 수집 → retrieve → generate."""
    started = time.perf_counter()
    if len(q["eip_ids"]) == 2:
        runs = collect_both(*q["eip_ids"], q["question"])
        model = settings()["gms"]["compare_chat_model"]
    else:
        runs = [collect(q["eip_ids"][0], q["question"])]
        model = settings()["gms"]["chat_model"]
    queries = {run["eip_id"]: run["queries"] for run in runs}
    result = ask(q["eip_ids"], q["question"], queries=queries)
    answer, sources = result["answer"], result["sources"]
    return {"answer": answer, "seconds": time.perf_counter() - started, "model": model,
            "not_found": says_not_found(answer), "sources": len(sources),
            "cited": cited_sources(answer, sources), "invalid": sorted(invalid_citations(answer, sources)),
            "fetched": [f["doc_id"] for run in runs for f in run["fetched"]]}


def _demote_headings(text: str) -> str:
    """답변 안의 # 제목이 기록 문서의 목차를 흐트러뜨리지 않게 굵은 글씨로 바꾼다."""
    return re.sub(r"^#{1,6}\s*(.+)$", r"**\1**", text, flags=re.M)


def render(records: list[dict]) -> str:
    gms = settings()["gms"]
    lines = [
        "RAG 사용 전후 답변 기록 (F2015)",
        "",
        f"생성: {datetime.now():%Y-%m-%d %H:%M} · `python scripts/compare_rag.py`. 채점과 분석은 "
        "[RAG 전후 품질 비교](RAG_전후_품질비교.md)에 있다. 이 파일은 스크립트가 쓴 원본 기록이라 손으로 고치지 않는다.",
        "",
        f"- **모델:** 단일 질문 `{gms['chat_model']}`, 두 표준 비교 `{gms['compare_chat_model']}`. 전후 모두 같은 모델이다.",
        "- **RAG 없이:** 표준 표시명·제목과 질문만 준다. 모르면 모른다고 말하고 출처를 댈 수 있으면 밝히라고 지시한다.",
        "- **RAG 사용:** 서비스와 같은 흐름(관련 문서 수집 → retrieve → generate). 인용한 근거만 아래에 적는다.",
        "",
    ]
    for r in records:
        q, base, rag = r["q"], r["without"], r["with"]
        cited = rag["cited"]
        lines += [
            f"## {q['id']}. {_targets(q['eip_ids']).replace(chr(10), ' ↔ ')}",
            "",
            f"**질문 ({q['kind']}):** {q['question']}",
            "",
            f"**정답 기준 (원문):** {q['reference']}",
            "",
            f"### RAG 없이 ({base['model']}, {base['seconds']:.1f}초)",
            "",
            _demote_headings(base["answer"]),
            "",
            f"### RAG 사용 ({rag['model']}, {rag['seconds']:.1f}초, 검색된 근거 {rag['sources']}건 중 인용 {len(cited)}건)",
            "",
            _demote_headings(rag["answer"]),
            "",
        ]
        if cited:
            lines.append("**인용한 근거**")
            lines.append("")
            lines += [f"- [근거 {s['number']}] ({s['source_type']}) [{s['title']} › {s['section_path'] or '–'}]({s['url']})"
                      for s in cited]
            lines.append("")
        if rag["invalid"]:
            lines += [f"경고: 근거 목록에 없는 번호 인용 {rag['invalid']}", ""]
        if rag["fetched"]:
            lines += [f"이번 실행에서 새로 색인한 문서: {', '.join(rag['fetched'])}", ""]
        lines += ["---", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="이 ID의 질문만 실행하고 화면에만 출력 (예: Q3)")
    args = parser.parse_args()
    questions = [q for q in QUESTIONS if not args.only or q["id"] == args.only]
    if not questions:
        parser.error(f"없는 질문 ID: {args.only}")

    records = []
    for q in questions:
        print(f"[{q['id']}] {q['question']}", flush=True)
        base = without_rag(q)
        print(f"   RAG 없이 {base['seconds']:.1f}초 · 확인 불가 표현 {base['not_found']}", flush=True)
        rag = with_rag(q)
        print(f"   RAG 사용 {rag['seconds']:.1f}초 · 근거 {rag['sources']}건 중 인용 {len(rag['cited'])}건"
              f" · 확인 불가 표현 {rag['not_found']} · 목록 밖 번호 {rag['invalid']}", flush=True)
        records.append({"q": q, "without": base, "with": rag})

    text = render(records)
    if args.only:
        print("\n" + text)
    else:
        OUTPUT.write_text(text, encoding="utf-8")
        print(f"\n기록: {OUTPUT}")


if __name__ == "__main__":
    main()
