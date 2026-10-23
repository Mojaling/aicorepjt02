"""검증 4.5 검색 방식 비교 (F2014). 같은 질문에 유사도 검색과 MMR을 각각 적용해 근거 목록이 어떻게 달라지는지 본다.

    python tests/check_search.py

두 방식은 표준 범위·검색어·후보(mmr_fetch_k)·근거 수(top_k_original·top_k_related)가 같고, 후보에서 고르는 방식만 다르다.
  유사도: 후보를 질문과 가까운 순으로 자른다.
  MMR: 질문과 가깝되 이미 고른 청크와 덜 겹치는 청크를 차례로 고른다(mmr_lambda). λ0.5 는 값을 정한 근거로 함께 남긴다.
검색어는 수집 이력에 남은 그 질문의 영어 검색어를 쓴다(이미 수집한 질문이라 수집을 건너뛴다). LLM을 부르지 않아
실행할 때마다 결과가 같다. 근거 목록을 docs/검색방식_비교기록.md 에 쓴다.
"""
import re
from datetime import datetime
from pathlib import PurePosixPath

import numpy as np

from _common import ROOT, check, summary
from _reference import ROWS

from config import settings
from data_prep.collect import collect, load_items
from rag.graph import retrieve
from services.compare import collect_both
from vectorstore.store import SOURCE_TYPE_METADATA, document_store

OUTPUT = ROOT / "docs" / "검색방식_비교기록.md"

# 질문, 수집 이력의 검색어를 쓸지, 정답 근거(이름, 표준, 원문 문장 패턴). 패턴은 원문에서 확인했다.
QUESTIONS = [
    ("S1", ["721"], "tokenURI는 꼭 구현해야 하나요?", True,
     [("메타데이터 확장 OPTIONAL", "721", r"metadata extension\*\* is OPTIONAL"),
      ("tokenURI 선언", "721", r"function tokenURI\(")]),
    # check_answers.py 와 같은 조건(질문만으로 검색). λ0.5 에서 일괄 전송 청크가 빠졌던 질문이다.
    ("S2", ["1155"], "여러 토큰을 한 번에 전송하는 함수가 있나요?", False,
     [("일괄 전송 설명 (Usage)", "1155", r"allows for batch transfers of multiple token IDs"),
      ("safeBatchTransferFrom 선언", "1155", r"function safeBatchTransferFrom\(")]),
    ("S3", ["20"], "decimals() 함수는 반드시 구현해야 하나요? 그리고 0개를 보내는 transfer는 실패시켜야 하나요?", True,
     [("decimals OPTIONAL", "20", r"OPTIONAL - This method can be used[\s\S]*function decimals\(\)"),
      ("0개 전송도 정상 전송", "20", r"Transfers of 0 values MUST be treated")]),
    ("S4", ["2612"], "permit 서명은 언제 만료되고, 만료를 어떻게 검사하나요?", True,
     [("deadline 검사", "2612", r"less than or equal to `deadline`"),
      ("만료 없는 permit", "2612", r"effectively never expire")]),
    ("S5", ["4907"], "대여 기간(expires)이 지나면 userOf는 무엇을 돌려주나요? supportsInterface에 쓰는 인터페이스 ID도 알려 주세요.", True,
     [("만료 시 영 주소", "4907", r"no user or the user is expired"),
      ("인터페이스 ID", "4907", r"0xad092b5c")]),
    ("S6", ["4844"], "blob 데이터를 일정 기간 뒤에 지우도록 한 이유가 뭔가요? 논의된 반론도 있었나요?", True,
     [("보관 기간 상수", "4844", r"MIN_EPOCHS_FOR_BLOB_SIDECARS_REQUESTS"),
      ("짧은 지연 뒤 삭제", "4844", r"deleted after only a relatively short delay")]),
    ("S7", ["721", "1155"], "여러 토큰을 한 번에 보내는 기능은 두 표준에서 어떻게 다른가요?", True,
     [("ERC-1155 일괄 전송", "1155", r"safeBatchTransferFrom")]),
    # 넓은 비교 질문: 요구사항 기준표의 근거 11개
    ("S8", ["721", "1155"], "NFT를 발행할 때 두 표준에서 반드시 구현해야 하는 것과 선택 사항을 비교해 줘", True,
     [(f"{name} ({'ERC-721' if eip == '721' else 'ERC-1155'})", eip, pattern)
      for name, p721, p1155 in ROWS for eip, pattern in (("721", p721), ("1155", p1155)) if pattern]),
]

cfg = settings()["retrieval"]
saved = dict(cfg)
LAMBDA = cfg["mmr_lambda"]
METHODS = [("유사도", "similarity", LAMBDA), (f"MMR λ{LAMBDA}", "mmr", LAMBDA), ("MMR λ0.5", "mmr", 0.5)]
SIM, MMR, MMR_LOW = (m[0] for m in METHODS)


def queries_for(eip_ids: list[str], question: str, collected: bool) -> dict:
    if not collected:
        return {}
    runs = collect_both(*eip_ids, question) if len(eip_ids) == 2 else [collect(eip_ids[0], question)]
    return {run["eip_id"]: run["queries"] for run in runs}


def evidence(eip_ids: list[str], question: str, queries: dict, search_type: str, lam: float) -> list[dict]:
    cfg.update(search_type=search_type, mmr_lambda=lam)
    try:
        return retrieve({"eip_ids": eip_ids, "question": question, "queries": queries})["sources"]
    finally:
        cfg.update(saved)


def chunks(sources: list[dict]) -> list[dict]:
    return [s for s in sources if s["source_type"] != SOURCE_TYPE_METADATA]


def redundancy(sources: list[dict]) -> float:
    """근거 청크끼리 임베딩 코사인 유사도의 평균. 낮을수록 서로 다른 내용을 담는다."""
    ids = [s["chunk_id"] for s in chunks(sources)]
    got = document_store()._collection.get(ids=ids, include=["embeddings"])
    vec = {i: np.asarray(e, dtype=float) for i, e in zip(got["ids"], got["embeddings"])}
    unit = [vec[i] / np.linalg.norm(vec[i]) for i in ids]
    pairs = [float(a @ b) for n, a in enumerate(unit) for b in unit[n + 1:]]
    return sum(pairs) / len(pairs) if pairs else 0.0


def hits(source: dict, needles: list[tuple]) -> list[str]:
    return [name for name, eip, pattern in needles if source["eip_id"] == eip and re.search(pattern, source["text"])]


def in_original(source: dict) -> bool:
    """근거가 그 표준 자신의 원문 청크인지. 관련 문서(다른 표준 원문·개발 문서·토론)와 구분한다."""
    if source["source_type"] == SOURCE_TYPE_METADATA:
        return False
    return source["chunk_id"].split(":")[1] == PurePosixPath(load_items()[source["eip_id"]]["source_path"]).stem


def label(source: dict) -> str:
    if source["source_type"] == SOURCE_TYPE_METADATA:
        return f"메타데이터 ({source['title'].split(':')[0]})"
    _, doc_id, idx = source["chunk_id"].split(":")
    return f"{doc_id} › {source['section_path'] or '–'} #{idx}"


def key(source: dict) -> str:
    return source["chunk_id"] if source["source_type"] == SOURCE_TYPE_METADATA else source["chunk_id"].split(":", 1)[1]


def render(records: list[dict]) -> str:
    items = load_items()
    names = [m[0] for m in METHODS]
    lines = [
        "검색 방식 비교 기록 (F2014)",
        "",
        f"생성: {datetime.now():%Y-%m-%d %H:%M} · `python tests/check_search.py`. 분석은 [MMR 검색 비교](MMR_검색_비교.md)에 있다. "
        "이 파일은 스크립트가 쓴 기록이라 손으로 고치지 않는다.",
        "",
        "**같게 둔 조건:**",
        "",
        "- **표준 범위:** 선택 표준의 `related_eip`. 비교 질문은 두 표준을 따로 검색한다.",
        "- **검색어:** 질문 + 수집 이력에 남은 그 질문의 영어 검색어 (S2만 질문 하나).",
        f"- **후보:** 검색어마다 상위 {cfg['mmr_fetch_k']}개를 모아 청크마다 가장 가까운 거리를 남긴다.",
        f"- **근거 수:** 표준마다 원문 {cfg['top_k_original']}개 + 관련 문서 {cfg['top_k_related']}개.",
        "- **고정 규칙:** 메타데이터와 Specification 첫 청크는 항상 넣고, 같은 절의 앞 청크를 함께 넣고, 중복을 없앤다.",
        "",
        f"**다르게 둔 것:** 후보에서 고르는 방식. 유사도는 거리순으로 자른다. MMR은 λ×(질문과의 가까움) − (1−λ)×(이미 고른 청크와의 최대 유사도)가 "
        f"큰 청크를 차례로 고른다. λ{LAMBDA}가 현재 설정이고, λ0.5는 값을 정한 근거로 남긴다.",
        "",
        "## 요약",
        "",
        f"칸은 {' / '.join(names)} 순서다. 평균 중복도는 근거 청크끼리 임베딩 코사인 유사도의 평균이며, 낮을수록 서로 다른 내용을 담는다.",
        "",
        "| 질문 | 근거 수 | 서로 다른 절 | 평균 중복도 | 정답 근거 | 유사도와 같은 근거 |",
        "|---|---|---|---|---|---|",
    ]
    for r in records:
        def cells(fn, methods=names):
            return " / ".join(fn(r["results"][n]) for n in methods)
        lines.append(" | ".join([
            f"| {r['id']}",
            cells(lambda x: str(len(x["sources"]))),
            cells(lambda x: str(x["sections"])),
            cells(lambda x: f"{x['redundancy']:.3f}"),
            cells(lambda x: f"{len(x['found'])}/{len(r['needles'])}"),
            "– / " + cells(lambda x: str(x["common"]), names[1:]),
        ]) + " |")
    lines += ["", "## 질문별 근거 목록", ""]
    for r in records:
        res = r["results"]
        targets = " ↔ ".join(items[e]["display_name"] for e in r["eip_ids"])
        lines += [f"### {r['id']}. {targets} · {r['question']}", ""]
        lines += [f"검색어: {', '.join(f'`{q}`' for qs in r['queries'].values() for q in qs) or '(질문만)'}", ""]
        lines += [f"| 정답 근거 | {' | '.join(names)} |", "|---|" + "---|" * len(names)]
        for name, _, _ in r["needles"]:
            lines.append(f"| {name} | " + " | ".join("○" if name in res[n]["found"] else "×" for n in names) + " |")
        lines += ["", f"| 근거 (문서 › 절 #청크 순번) | {' | '.join(names)} |", "|---|" + "---|" * len(names)]
        rows: dict[str, dict] = {}
        for n in names:
            for s in res[n]["sources"]:
                rows.setdefault(key(s), {"source": s})[n] = s["number"]
        for row in rows.values():
            star = " ★" if hits(row["source"], r["needles"]) else ""
            lines.append(f"| {row['source']['eip_id']} · {label(row['source'])}{star} | "
                         + " | ".join(str(row.get(n, "")) for n in names) + " |")
        lines += ["", "숫자는 그 방식의 근거 번호, ★는 정답 근거가 든 청크다.", ""]
    return "\n".join(lines)


records = []
for qid, eip_ids, question, collected, needles in QUESTIONS:
    queries = queries_for(eip_ids, question, collected)
    results = {}
    for name, search_type, lam in METHODS:
        sources = evidence(eip_ids, question, queries, search_type, lam)
        results[name] = {
            "sources": sources,
            "sections": len({(s["title"], s["section_path"]) for s in chunks(sources)}),
            "redundancy": redundancy(sources),
            "found": {h for s in sources for h in hits(s, needles)},
            "found_original": {h for s in sources if in_original(s) for h in hits(s, needles)},
        }
    base = {key(s) for s in results[SIM]["sources"]}
    for name in results:
        results[name]["common"] = len(base & {key(s) for s in results[name]["sources"]})
    records.append({"id": qid, "eip_ids": eip_ids, "question": question, "queries": queries,
                    "needles": needles, "results": results})
    s, m = results[SIM], results[MMR]
    check(f"{qid} 근거 목록 ({SIM} → {MMR})", None,
          f"근거 {len(s['sources'])} → {len(m['sources'])}건 · 공통 {m['common']}건 · 서로 다른 절 {s['sections']} → {m['sections']} · "
          f"중복도 {s['redundancy']:.3f} → {m['redundancy']:.3f} · 정답 근거 {len(s['found'])} → {len(m['found'])}/{len(needles)}")

differ = [r["id"] for r in records if r["results"][MMR]["common"] < len(r["results"][SIM]["sources"])
          or len(r["results"][MMR]["sources"]) != len(r["results"][SIM]["sources"])]
check("같은 질문에 두 방식을 적용하면 근거 목록이 달라짐", bool(differ), f"{len(differ)}/{len(records)}개 질문에서 다름")

mean = {n: sum(r["results"][n]["redundancy"] for r in records) / len(records) for n in (SIM, MMR, MMR_LOW)}
check("MMR 근거가 유사도 검색 근거보다 서로 덜 겹침 (평균 중복도)", mean[MMR] < mean[SIM],
      f"{SIM} {mean[SIM]:.3f} · {MMR} {mean[MMR]:.3f} · {MMR_LOW} {mean[MMR_LOW]:.3f}")

found = {n: sum(len(r["results"][n]["found"]) for r in records) for n in (SIM, MMR, MMR_LOW)}
total = sum(len(r["needles"]) for r in records)


def diff(a: str, b: str, field: str = "found") -> list[str]:
    """a 가 찾았는데 b 가 놓친 정답 근거."""
    return [f"{r['id']} {h}" for r in records for h in sorted(r["results"][a][field] - r["results"][b][field])]


check(f"{MMR} 정답 근거 합계가 {SIM} 이상", found[MMR] >= found[SIM],
      f"{SIM} {found[SIM]}/{total} · {MMR} {found[MMR]}/{total}")
lost_original = diff(SIM, MMR, "found_original")
check(f"{MMR}이 선택 표준 원문에서 {SIM} 검색이 찾은 정답 근거를 놓치지 않음", not lost_original,
      f"놓침 {lost_original}" if lost_original else "놓친 것 없음")
check("정답 근거 차이", None, f"{MMR}만 찾음 {diff(MMR, SIM) or '없음'} · {SIM}만 찾음 {diff(SIM, MMR) or '없음'}")
check(f"{MMR_LOW} (값을 정한 근거)", None,
      f"정답 근거 {found[MMR_LOW]}/{total} · {SIM} 대비 놓침 {diff(SIM, MMR_LOW) or '없음'}")

broad = records[-1]["results"]
check("넓은 비교 질문: MMR의 기준 근거 확보가 유사도 검색 이상", len(broad[MMR]["found"]) >= len(broad[SIM]["found"]),
      f"기준 근거 {len(records[-1]['needles'])}개 중 {SIM} {len(broad[SIM]['found'])} · {MMR} {len(broad[MMR]['found'])} · "
      f"{MMR_LOW} {len(broad[MMR_LOW]['found'])}")

OUTPUT.write_text(render(records), encoding="utf-8")
print(f"\n기록: {OUTPUT}")
summary()
