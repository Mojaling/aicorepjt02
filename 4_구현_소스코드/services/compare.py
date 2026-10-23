"""두 표준 비교 및 의존 관계 확인 (F2010, 기획 4·6절).

의존 관계는 eips.json 의 requires·required_by 로 계산한다(LLM을 거치지 않는다).
비교 질문은 두 표준 각각의 관련 문서를 A → B 순서로 수집한 뒤 retrieve → generate 를 비교 모드로 실행한다.
"""
from pathlib import PurePosixPath

from data_prep.collect import collect, load_items


def conversation_key(a: str, b: str) -> str:
    """비교 대화는 두 표준 조합마다 따로 저장한다. A·B 순서를 바꿔도 같은 대화다."""
    return "cmp:" + "|".join(sorted((a, b), key=int))


def relations(a: str, b: str) -> dict:
    items = load_items()
    ia, ib = items[a], items[b]
    return {
        "shared_requires": sorted(set(ia["requires_ids"]) & set(ib["requires_ids"]), key=int),
        "a_requires_b": b in ia["requires_ids"],
        "b_requires_a": a in ib["requires_ids"],
        "required_by_both": sorted(set(ia["required_by"]) & set(ib["required_by"]), key=int),
    }


def collect_both(a: str, b: str, question: str, history: list[dict] | None = None, on_step=None) -> list[dict]:
    """두 표준의 관련 문서를 차례로 수집한다. 상대 표준의 원문은 후보에서 빼고(이미 반대편 근거다),
    진행 단계 이름 앞에 어느 표준인지 붙인다."""
    items, runs = load_items(), []
    for eip_id, other in ((a, b), (b, a)):
        name = items[eip_id]["display_name"]
        step = (lambda s, n=name: on_step(f"{n} · {s}")) if on_step else None
        runs.append(collect(eip_id, question, history, on_step=step,
                            exclude_doc_ids=(PurePosixPath(items[other]["source_path"]).stem,)))
    return runs
