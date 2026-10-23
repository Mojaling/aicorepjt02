"""자연어 조건 탐색 (F2011, 기획 7절).

1. 번호 검색: 입력이 번호나 별칭(ERC-4626, 4626)뿐이면 LLM 없이 바로 그 표준을 돌려준다.
2. 조건 해석: 명시 조건(상태·분류·유형·작성 연도·번호)과 의미 조건(영어 검색 문장)을 나눈다. LLM 결과는 허용 값으로 다시 거른다.
3. 후보 검색: 의미 조건으로 eip_metadata 를 검색하되 상태·분류·유형은 색인 필터로 건다. 작성 연도는 결과에서 거른다.
4. 표준 선별: LLM 이 후보 중 의미 조건에 맞는 표준만 고른다. 고른 표준도 명시 조건을 다시 확인한다.
"""
import re

from config import settings
from data_prep.collect import load_items
from rag.llm import invoke_json
from rag.prompts import EXPLORE_PARSE_SYSTEM, EXPLORE_SELECT_SYSTEM, EXPLORE_SELECT_USER
from vectorstore.store import metadata_store

ALLOWED = {
    "status": {"Final", "Review"},
    "category": {"ERC", "Core", "Networking", "Interface"},
    "type": {"Standards Track", "Meta", "Informational"},
}
ONLY_NUMBER = re.compile(r"^\s*(?:(?:EIP|ERC)\s*-?\s*)?(\d{1,5})\s*(번)?\s*$", re.I)
CANDIDATES_PER_QUERY = 15
MAX_CANDIDATES = 20
MAX_SELECTED = 6


def direct_lookup(text: str) -> str | None:
    """입력이 번호·별칭 하나뿐이면 그 표준 번호를 돌려준다."""
    m = ONLY_NUMBER.match(text)
    return m.group(1) if m and m.group(1) in load_items() else None


def parse_conditions(text: str) -> dict:
    data = invoke_json([{"role": "system", "content": EXPLORE_PARSE_SYSTEM}, {"role": "user", "content": text}])
    cond = {key: [v for v in (data.get(key) or []) if v in allowed] for key, allowed in ALLOWED.items()}
    if set(cond["status"]) == ALLOWED["status"]:
        cond["status"] = []  # Final·Review 둘 다면 조건이 없는 것과 같다 (탐색 대상이 원래 이 둘뿐이다)
    for key in ("created_from", "created_to"):
        value = data.get(key)
        cond[key] = int(value) if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()) else None
    cond["numbers"] = [str(n) for n in (data.get("numbers") or []) if str(n) in load_items()]
    cond["unsupported_status"] = [str(s) for s in (data.get("unsupported_status") or [])]
    cond["semantic_query_en"] = (data.get("semantic_query_en") or "").strip()
    cond["semantic_ko"] = (data.get("semantic_ko") or "").strip()
    return cond


def matches(item: dict, cond: dict) -> bool:
    """명시 조건을 eips.json 값으로 확인한다. 화면에 낼 표준은 모두 이 검사를 통과해야 한다."""
    for key in ALLOWED:
        if cond[key] and item[key] not in cond[key]:
            return False
    year = int((item["created"] or "0")[:4] or 0)
    if cond["created_from"] and year < cond["created_from"]:
        return False
    if cond["created_to"] and year > cond["created_to"]:
        return False
    return True


def _where(cond: dict) -> dict | None:
    clauses = [{key: {"$in": cond[key]}} for key in ALLOWED if cond[key]]
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def search_candidates(text: str, cond: dict) -> list[str]:
    """의미 조건(영어·원문)으로 메타데이터를 검색한다. 사용자가 적은 번호의 표준과,
    그 번호를 requires 로 쓰는 표준을 앞에 둔다(“ERC-4626을 확장한 표준” 같은 조건)."""
    items, store, where = load_items(), metadata_store(), _where(cond)
    best: dict[str, float] = {}
    for query in filter(None, (cond["semantic_query_en"], text)):
        for doc, distance in store.similarity_search_with_score(query, k=CANDIDATES_PER_QUERY, filter=where):
            eip_id = doc.metadata["eip_id"]
            best[eip_id] = min(distance, best.get(eip_id, distance))
    ranked = sorted(best, key=best.get)
    related = [i for n in cond["numbers"] for i in items[n]["required_by"]]
    ordered = list(dict.fromkeys([*cond["numbers"], *related, *ranked]))
    return [i for i in ordered if matches(items[i], cond)][:MAX_CANDIDATES]


def _candidate_line(item: dict) -> str:
    summary = item["description"] or (item["abstract"] or {}).get("text", "")
    return (f"[{item['eip_id']}] {item['display_name']}: {item['title']} · {item['status']} · "
            f"{item['category'] or item['type']} · {item['created']} · requires {item['requires'] or '없음'} — {summary[:240]}")


def select(text: str, cond: dict, candidate_ids: list[str]) -> tuple[list[dict], list[dict], list[str]]:
    items = load_items()
    data = invoke_json([
        {"role": "system", "content": EXPLORE_SELECT_SYSTEM.format(max_selected=MAX_SELECTED)},
        {"role": "user", "content": EXPLORE_SELECT_USER.format(
            text=text, semantic=cond["semantic_ko"] or cond["semantic_query_en"] or "(없음)",
            candidates="\n".join(_candidate_line(items[i]) for i in candidate_ids))},
    ], model=settings()["gms"].get("explore_chat_model"))
    allowed, selected, invalid = set(candidate_ids), [], []
    for s in data.get("selected", []):
        eip_id = str(s.get("id", "")).strip().removeprefix("ERC-").removeprefix("EIP-")
        if eip_id in allowed and matches(items[eip_id], cond) and all(x["eip_id"] != eip_id for x in selected):
            selected.append({"eip_id": eip_id, "reason": s.get("reason", "")})
        elif eip_id not in allowed:
            invalid.append(eip_id)
    chosen = {s["eip_id"] for s in selected}
    reasons = {str(e.get("id", "")).strip().removeprefix("ERC-").removeprefix("EIP-"): e.get("reason", "")
               for e in data.get("excluded", [])}
    excluded = [{"eip_id": i, "reason": reasons.get(i, "선별 응답에서 고르지 않음")} for i in candidate_ids if i not in chosen]
    return selected[:MAX_SELECTED], excluded, invalid


def explore(text: str, on_step=None) -> dict:
    step = on_step or (lambda label: None)
    result = {"text": text, "direct": None, "conditions": None, "candidates": [], "selected": [], "excluded": [],
              "invalid_ids": []}
    direct = direct_lookup(text)
    if direct:
        result["direct"] = direct
        result["selected"] = [{"eip_id": direct, "reason": "입력한 번호와 일치하는 표준"}]
        return result

    step("조건 해석")
    cond = parse_conditions(text)
    result["conditions"] = cond
    if cond["unsupported_status"] and not cond["status"]:
        return result  # Final·Review 밖의 상태만 요구했다. 화면이 안내한다

    step("후보 검색")
    result["candidates"] = search_candidates(text, cond)
    if not result["candidates"]:
        return result

    step("표준 선별")
    result["selected"], result["excluded"], result["invalid_ids"] = select(text, cond, result["candidates"])
    return result
