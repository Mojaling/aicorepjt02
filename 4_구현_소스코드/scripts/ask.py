"""터미널에서 질문한다. 관련 문서 수집 → retrieve → generate 순서로 실행한다. 화면을 만들기 전 검증용이다.

    python scripts/ask.py 721 "tokenURI는 꼭 구현해야 하나요?"
    python scripts/ask.py 721,1155 "두 표준에서 반드시 구현할 것을 비교해 줘"   # 두 표준 비교
    python scripts/ask.py 721 "..." --no-collect   # 수집 없이 이미 색인한 문서로만 답
    python scripts/ask.py 721 "..." --all          # 인용하지 않은 근거까지 모두 출력
    python scripts/ask.py --graph                  # 그래프 구조 출력 (검증 4.3)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import MissingKeyError  # noqa: E402
from data_prep.collect import collect  # noqa: E402
from rag.citations import cited_sources, invalid_citations  # noqa: E402
from rag.graph import ask, graph  # noqa: E402
from services.compare import collect_both  # noqa: E402


def print_collection(run: dict) -> None:
    print(f"[수집] 기본 원문 {run['base']['doc_id']}: {run['base']['status']}")
    if run["skipped"] and not run["candidates"]:
        print(f"[수집] {run['skipped']}")
        if run["queries"]:
            print(f"[수집] 검색에 함께 쓸 검색어: {run['queries']}")
        return
    print(f"[수집] 검색어: {run['queries']}")
    if run.get("already_searched"):
        print(f"[수집] 이미 검색한 검색어: {run['already_searched']}")
    for f in run.get("search_failed", []):
        print(f"[수집] 검색 실패: {f['source']} ({f['error']})")
    print(f"[수집] 후보 {len(run['candidates'])}개 → 선택 {len(run['selected'])}개 · 제외 {len(run['excluded'])}개"
          + (f" · 목록에 없는 ID {run['invalid_ids']}" if run["invalid_ids"] else ""))
    for c in run["selected"]:
        print(f"   선택 {c['id']} ({c['source_type']}) {c['title']} — {c['reason']}")
    for c in run["excluded"]:
        print(f"   제외 {c['id']} ({c['source_type']}) {c['title']} — {c['reason']}")
    for f in run["fetched"]:
        print(f"   색인 {f['doc_id']}: 청크 {f['chunks']}개")
    for f in run["failed"]:
        print(f"   수집 실패 {f['doc_id']}: {f['error']}")
    print()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("eip_id", nargs="?", help="표준 번호")
    parser.add_argument("question", nargs="?", help="질문")
    parser.add_argument("--graph", action="store_true", help="그래프 구조를 Mermaid로 출력")
    parser.add_argument("--all", action="store_true", help="검색된 근거를 모두 출력")
    parser.add_argument("--no-collect", action="store_true", help="관련 문서 수집을 건너뜀")
    args = parser.parse_args()

    if args.graph:
        print(graph().get_graph().draw_mermaid())
        return
    if not (args.eip_id and args.question):
        parser.error("표준 번호와 질문을 함께 넣으세요.")

    eip_ids = [e.strip() for e in args.eip_id.split(",") if e.strip()]
    if len(eip_ids) not in (1, 2) or len(set(eip_ids)) != len(eip_ids):
        parser.error("표준 번호는 하나, 또는 서로 다른 두 개를 쉼표로 넣으세요 (예: 721,1155).")
    try:
        queries = {}
        if not args.no_collect:
            runs = collect_both(*eip_ids, args.question) if len(eip_ids) == 2 else [collect(eip_ids[0], args.question)]
            for run in runs:
                print_collection(run)
                queries[run["eip_id"]] = run["queries"]
        result = ask(eip_ids, args.question, queries=queries)
    except MissingKeyError as e:
        sys.exit(str(e))

    answer, sources = result["answer"], result["sources"]
    print(answer, "\n")
    used = cited_sources(answer, sources)
    if used:
        print(f"답변에 사용한 근거 {len(used)}건 (검색된 근거 {len(sources)}건 중)")
        for s in used:
            print(f"  [근거 {s['number']}] ({s['source_type']}) {s['title']} › {s['section_path']}  {s['url']}")
    else:
        print("ⓘ 답변에 인용된 근거가 없습니다.")
    bad = invalid_citations(answer, sources)
    if bad:
        print(f"경고: 근거 목록에 없는 번호를 인용함 {sorted(bad)}")
    if args.all:
        print("\n검색된 근거 전체:")
        for s in sources:
            print(f"  [근거 {s['number']}] ({s['source_type']}) {s['title']} › {s['section_path']}")


if __name__ == "__main__":
    main()
