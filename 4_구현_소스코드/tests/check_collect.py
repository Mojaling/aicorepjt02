"""검증 4.2 문서 수집과 색인 (F2003·F2004, NF2002).

    python tests/check_collect.py

처음 실행하면 실제로 수집하고, 두 번째부터는 같은 질문이라 수집을 건너뛴다(그것도 검증 항목이다).
"""
from _common import check, summary

from data_prep.collect import collect, load_items
from vectorstore.store import count, document_store, indexed_chunks

EIP, QUESTION = "2612", "permit 서명은 언제 만료되고, 만료를 어떻게 검사하나요?"
item = load_items()[EIP]

first = collect(EIP, QUESTION)
check("선택한 표준의 원문이 항상 색인됨 (선별과 무관)", bool(indexed_chunks(EIP, "erc-2612")),
      f"기본 원문 {first['base']['status']}")

if first["skipped"]:
    check("검색어 추출 결과 (이전 실행 기록)", None, " · ".join(first["queries"]))
    check("같은 질문은 다시 수집하지 않음", True, first["skipped"])
else:
    queries = first["queries"]
    check("검색어 추출: 영어 검색어를 파싱 가능한 목록으로 받음", bool(queries) and all(isinstance(q, str) for q in queries),
          " · ".join(queries))
    check("검색어 추출: 첫 검색어에 선택 표준 이름이 들어감", item["display_name"].lower() in queries[0].lower())
    ids = {c["id"] for c in first["candidates"]}
    check("후보 선별: 고른 문서가 모두 후보 목록에 있음", all(c["id"] in ids for c in first["selected"])
          and not first["invalid_ids"], f"후보 {len(ids)}개 → 선택 {len(first['selected'])}개 · 제외 {len(first['excluded'])}개")
    for c in first["selected"]:
        check("선택", None, f"{c['source_type']} · {c['title']} — {c['reason']}")
    for c in first["excluded"][:5]:
        check("제외", None, f"{c['source_type']} · {c['title']} — {c['reason']}")
    check("고른 문서가 색인됨", all(indexed_chunks(EIP, f["doc_id"]) for f in first["fetched"]),
          ", ".join(f"{f['doc_id']} {f['chunks']}개" for f in first["fetched"]) or "새로 고른 문서 없음")

    before = count(document_store())
    second = collect(EIP, QUESTION)
    check("같은 질문을 다시 물으면 수집하지 않음", second["skipped"] is not None and not second["fetched"],
          second["skipped"] or "")
    check("다시 물어도 청크 수가 늘지 않음", count(document_store()) == before, f"{before}개")

summary()
