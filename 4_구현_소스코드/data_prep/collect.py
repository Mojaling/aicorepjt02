"""관련 문서 수집 (F2003·F2004). 질문을 받으면 retrieve → generate 그래프보다 먼저 실행한다.

1. 기본 원문: 선택한 표준의 원문은 규칙으로 항상 색인한다. LLM 선별을 거치지 않는다.
2. 검색어 추출(프롬프트 1) → 3. 출처별 후보 검색 → 4. 후보 선별(프롬프트 2) → 5. 본문 수집·청킹·색인

같은 질문, 이미 검색한 검색어, 이미 색인한 문서는 다시 수집하지 않는다. (NF2002)
실패한 요청은 수집 완료로 기록하지 않고 failed 에 남겨 다음 질문 때 다시 시도한다.
실행마다 검색어·후보·선별 결과·수집 결과를 개발용 로그(collect_runs.jsonl)에 남긴다.
"""
import datetime as dt
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import PurePosixPath

from config import path, settings
from data_prep.sources import (SOURCE_TYPE_ORIGINAL, discussion_candidate, fetch_candidate, fetch_original,
                               search_ethorg, search_magicians)
from rag.citations import strip_citations
from rag.llm import invoke_json
from rag.prompts import QUERY_SYSTEM, QUERY_USER, SELECT_SYSTEM, SELECT_USER
from vectorstore.store import index_document, indexed_chunks, indexed_text, is_indexed, search_metadata

MENTION = re.compile(r"\b(?:EIP|ERC)[-\s]?(\d{1,5})\b|eip-(\d{1,5})\.md", re.I)


@lru_cache
def load_items() -> dict:
    data = json.loads(path(settings()["data"]["eips_path"]).read_text(encoding="utf-8"))
    return {it["eip_id"]: it for it in data["items"]}


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _load_state() -> dict:
    p = path(settings()["collection"]["log_path"])
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_state(state: dict) -> None:
    p = path(settings()["collection"]["log_path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def _append_run(run: dict) -> None:
    p = path(settings()["collection"]["run_log_path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(run, ensure_ascii=False) + "\n")


def _sync_with_index(eip_id: str, std: dict) -> None:
    """수집 이력에는 있는데 색인에서 사라진 문서가 있으면(예: data/chroma 삭제) 이력을 비워 다시 수집하게 한다."""
    missing = [doc_id for doc_id in std["docs"] if not indexed_chunks(eip_id, doc_id)]
    if missing:
        for doc_id in missing:
            del std["docs"][doc_id]
        std["questions"].clear()
        std["queries"].clear()


def _doc_id(item: dict) -> str:
    return PurePosixPath(item["source_path"]).stem


def ensure_original(item: dict, force: bool = False) -> dict:
    """선택한 표준의 기본 원문을 색인한다. 같은 본문·설정으로 이미 색인했으면 다시 받지 않는다."""
    doc_id = _doc_id(item)
    if not force and is_indexed(item["eip_id"], doc_id, item["content_hash"]):
        return {"doc_id": doc_id, "status": "이미 색인됨"}
    doc = fetch_original(item)
    n = index_document(doc, item["eip_id"])
    return {"doc_id": doc_id, "status": "색인", "chunks": n, "hash_matches_metadata": doc["hash_matches_metadata"]}


def target_text(item: dict) -> str:
    lines = [f"{item['display_name']}: {item['title']} ({item['status']})"]
    if item["description"]:
        lines.append(f"설명: {item['description']}")
    if item["abstract"]:
        lines.append(f"요약: {item['abstract']['text'][:400]}")
    return "\n".join(lines)


def extract_queries(item: dict, question: str, history: list[dict] | None = None) -> list[str]:
    """프롬프트 1. 영어 검색어 목록을 받고, 첫 검색어에 선택한 표준 이름이 없으면 앞에 붙인다. (F2003)"""
    max_q = settings()["collection"]["max_queries"]
    recent = "\n".join(f"{m['role']}: {strip_citations(m['content'])[:300]}" for m in (history or [])[-2:]) or "(없음)"
    data = invoke_json([
        {"role": "system", "content": QUERY_SYSTEM.format(max_queries=max_q)},
        {"role": "user", "content": QUERY_USER.format(target=target_text(item), history=recent, question=question)},
    ])
    queries = [q.strip() for q in data.get("queries", []) if isinstance(q, str) and q.strip()][:max_q]
    name = item["display_name"]
    if not queries or name.lower() not in queries[0].lower():
        queries.insert(0, f"{name} {item['title']}")
    return queries[:max_q]


def related_standard_candidates(item: dict, queries: list[str]) -> list[dict]:
    """관련 표준 원문 후보: requires → 원문에서 언급한 표준(많이 언급한 순) → 메타데이터 의미 검색."""
    items, limit = load_items(), settings()["collection"]["max_related_standards"]
    reasons: dict[str, str] = {}
    for n in item["requires_ids"]:
        reasons.setdefault(n, "requires로 연결된 표준")
    mentions = Counter(a or b for a, b in MENTION.findall(indexed_text(item["eip_id"], _doc_id(item))))
    for n, c in mentions.most_common():
        reasons.setdefault(n, f"원문에서 {c}번 언급")
    for q in queries:
        for doc in search_metadata(q, k=4):
            reasons.setdefault(doc.metadata["eip_id"], f"‘{q}’ 메타데이터 검색 결과")
    reasons.pop(item["eip_id"], None)
    out = []
    for n, why in reasons.items():
        other = items.get(n)
        if not other:
            continue  # Final·Review 밖의 표준은 메타데이터가 없어 후보로 내지 않는다
        summary = other["description"] or (other["abstract"] or {}).get("text", "")
        out.append({
            "source_type": SOURCE_TYPE_ORIGINAL,
            "doc_id": _doc_id(other),
            "title": f"{other['display_name']}: {other['title']} ({other['status']})",
            "description": f"{why}. {summary[:200]}",
            "url": other["url"],
            "fetch": {"eip_id": n},
        })
        if len(out) >= limit:
            break
    return out


def select_candidates(item: dict, question: str, candidates: list[dict]) -> tuple[list, list, list]:
    """프롬프트 2. 후보 ID만 받아들이고, 목록에 없는 ID는 버리고 기록한다. (F2004)"""
    max_sel = settings()["collection"]["max_selected"]
    lines = "\n".join(f"[{c['id']}] ({c['source_type']}) {c['title']} — {c['description']}" for c in candidates)
    data = invoke_json([
        {"role": "system", "content": SELECT_SYSTEM.format(max_selected=max_sel)},
        {"role": "user", "content": SELECT_USER.format(target=target_text(item), question=question, candidates=lines)},
    ])
    by_id = {c["id"]: c for c in candidates}
    selected, invalid = [], []
    for s in data.get("selected", []):
        cid = str(s.get("id", "")).strip()
        if cid in by_id and len(selected) < max_sel and all(x["id"] != cid for x in selected):
            selected.append({**by_id[cid], "reason": s.get("reason", "")})
        elif cid not in by_id:
            invalid.append(cid)
    chosen = {c["id"] for c in selected}
    reasons = {str(e.get("id", "")).strip(): e.get("reason", "") for e in data.get("excluded", [])}
    excluded = [{**c, "reason": reasons.get(c["id"], "선별 응답에서 고르지 않음")}
                for c in candidates if c["id"] not in chosen]
    return selected, excluded, invalid


def _brief(c: dict) -> dict:
    return {k: c[k] for k in ("id", "source_type", "doc_id", "title", "url", "reason") if k in c}


def collect(eip_id: str, question: str, history: list[dict] | None = None, on_step=None,
            exclude_doc_ids: tuple[str, ...] = ()) -> dict:
    """관련 문서를 수집해 eip_documents 에 related_eip=eip_id 로 색인하고, 실행 기록을 돌려준다.
    exclude_doc_ids: 후보에서 뺄 문서. 비교 모드에서 상대 표준의 원문을 관련 문서로 또 모으지 않게 한다."""
    cfg = settings()["collection"]
    step = on_step or (lambda label: None)
    item = load_items()[eip_id]
    run = {"at": _now(), "eip_id": eip_id, "question": question, "queries": [], "already_searched": [],
           "candidates": [], "search_failed": [], "selected": [], "excluded": [], "invalid_ids": [],
           "fetched": [], "failed": [], "skipped": None}

    step("기본 원문 확인")
    run["base"] = ensure_original(item)

    state = _load_state()
    std = state.setdefault(eip_id, {"questions": {}, "queries": {}, "docs": {}, "failed": {}})
    _sync_with_index(eip_id, std)
    if _norm(question) in std["questions"]:
        run["skipped"] = "같은 질문의 관련 문서를 이미 수집함"
        run["queries"] = std["questions"][_norm(question)]["queries"]  # 검색 단계에서 다시 쓴다
        _append_run(run)
        return run

    step("검색어 추출")
    queries = extract_queries(item, question, history)
    new = [q for q in queries if _norm(q) not in std["queries"]]
    run["queries"], run["already_searched"] = queries, [q for q in queries if q not in new]

    candidates, search_failed = [], []
    if new:
        step("후보 검색")
        searches = (
            ("표준 원문", lambda: related_standard_candidates(item, new)),
            ("공식 토론 링크", lambda: [c for c in [discussion_candidate(item)] if c]),
            ("ethereum.org", lambda: search_ethorg(new, cfg["max_ethorg_docs"])),
            ("Ethereum Magicians", lambda: search_magicians(new, cfg["max_magicians_topics"])),
        )
        for name, search in searches:
            try:
                candidates += search()
            except Exception as e:  # 한 출처가 실패해도 나머지 출처로 계속한다
                search_failed.append({"source": name, "error": type(e).__name__})
        seen = {_doc_id(item), *std["docs"], *exclude_doc_ids}
        unique = []
        for c in candidates:
            if c["doc_id"] not in seen:
                seen.add(c["doc_id"])
                unique.append(c)
        candidates = [{**c, "id": f"C{i}"} for i, c in enumerate(unique, start=1)]
    run["candidates"], run["search_failed"] = [_brief(c) for c in candidates], search_failed

    if candidates:
        step("후보 선별")
        selected, excluded, invalid = select_candidates(item, question, candidates)
        run["selected"], run["excluded"], run["invalid_ids"] = [_brief(c) for c in selected], \
            [_brief(c) for c in excluded], invalid

        step("본문 수집·색인")
        for c in selected:
            try:
                doc = fetch_candidate(c, load_items())
                n = index_document(doc, eip_id)
            except Exception as e:
                std["failed"][c["doc_id"]] = {"error": type(e).__name__, "at": _now(), "url": c["url"]}
                run["failed"].append({"doc_id": c["doc_id"], "error": type(e).__name__})
                continue
            std["docs"][c["doc_id"]] = {"source_type": doc["source_type"], "title": doc["title"], "url": doc["url"],
                                        "license": doc["license"], "chunks": n, "collected_at": doc["collected_at"],
                                        "question": question}
            std["failed"].pop(c["doc_id"], None)
            run["fetched"].append({"doc_id": c["doc_id"], "title": doc["title"], "source_type": doc["source_type"],
                                   "chunks": n})

    if not search_failed:  # 검색이 실패한 출처가 있으면 다음에 다시 검색하도록 기록하지 않는다
        for q in new:
            std["queries"][_norm(q)] = {"at": _now(), "question": question}
        std["questions"][_norm(question)] = {"at": _now(), "queries": queries}
    if not new:
        run["skipped"] = "모든 검색어를 이미 검색함"
    _save_state(state)
    _append_run(run)
    return run
