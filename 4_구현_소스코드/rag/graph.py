"""LangGraph RAG 파이프라인: retrieve → generate 두 노드. (F2006·F2007)

retrieve: 선택한 표준의 메타데이터를 검색 없이 항상 넣고, 질문과 영어 검색어로 그 표준 범위를 검색한다.
          표준 원문과 관련 문서의 몫을 나누고, 검색된 청크마다 같은 절의 바로 앞 청크를 함께 가져온다.
          중복을 없앤 뒤 근거 번호를 매긴다. 비교 모드에서는 두 표준을 차례로 이렇게 검색한다.
generate: 답변 생성 프롬프트(비교 모드는 비교 프롬프트)로 근거만 써서 답하고, 주장마다 [근거 N]을 붙인다.
"""
import re
from functools import lru_cache
from pathlib import PurePosixPath
from typing import TypedDict

from langchain_core.documents import Document
from langgraph.graph import END, START, StateGraph

from config import settings
from data_prep.collect import load_items
from rag.citations import strip_citations
from rag.llm import chat_model
from rag.prompts import ANSWER_SYSTEM, ANSWER_USER, COMPARE_SYSTEM, COMPARE_USER
from vectorstore.store import (SOURCE_TYPE_METADATA, embeddings, metadata_store, previous_chunk, search_scoped,
                               specification_head)

HISTORY_TURNS = 4  # 이어지는 질문을 위해 넘기는 최근 메시지 수


class RAGState(TypedDict, total=False):
    eip_ids: list[str]      # 선택한 표준. 비교 모드에서는 두 개
    question: str
    queries: dict[str, list[str]]  # 표준별로 검색어 추출(프롬프트 1)이 만든 영어 검색어. 질문과 함께 검색에 쓴다
    history: list[dict]     # 이 표준(또는 비교 조합)의 이전 대화 {"role", "content"}
    sources: list[dict]     # 번호를 매긴 근거 목록
    answer: str


def _metadata_source(eip_id: str) -> dict | None:
    got = metadata_store()._collection.get(ids=[f"eip-{eip_id}"], include=["documents", "metadatas"])
    if not got["ids"]:
        return None
    meta = got["metadatas"][0]
    return {
        "source_type": SOURCE_TYPE_METADATA,
        "eip_id": eip_id,
        "title": f"{meta['display_name']}: {meta['title']}",
        "section_path": "메타데이터",
        "url": meta["url"],
        "text": got["documents"][0],
        "chunk_id": got["ids"][0],
    }


def _chunk_source(doc: Document) -> dict:
    m = doc.metadata
    return {
        "source_type": m["source_type"],
        "eip_id": m["related_eip"],
        "title": m["title"],
        "section_path": m["section_path"],
        "url": m["url"],
        # 첫 줄은 색인용 '문서 › 절' 접두어라 근거 본문에서는 뺀다.
        "text": doc.page_content.split("\n", 1)[-1],
        "chunk_id": m["chunk_id"],
    }


def _queries_for(eip_id: str, state: RAGState) -> list[str]:
    """한 표준 범위를 검색할 검색어: 질문 + 그 표준의 영어 검색어.
    한국어 질문만으로 검색하면 한국어 문서(ethereum.org) 쪽으로 쏠려 영어 검색어를 함께 쓴다.
    비교 모드에서는 상대 표준 번호만 들어 있는 검색어를 뺀다(그 표준을 찾는 검색어라서)."""
    others = [e for e in state["eip_ids"] if e != eip_id]
    mentions = lambda q, n: re.search(rf"(?<!\d){n}(?!\d)", q)  # noqa: E731
    own = [q for q in state.get("queries", {}).get(eip_id, [])
           if mentions(q, eip_id) or not any(mentions(q, o) for o in others)]
    return list(dict.fromkeys([state["question"], *own]))


def _dedupe_key(source: dict) -> str:
    """같은 문서의 같은 청크는 어느 표준 범위에서 검색됐든 한 번만 근거로 쓴다.
    청크 ID `관련항목:문서:순번`에서 관련항목을 뺀 부분이 같으면 같은 청크다."""
    cid = source["chunk_id"]
    return cid if cid.startswith("eip-") else cid.split(":", 1)[1]


def retrieve(state: RAGState) -> dict:
    """표준마다 따로 메타데이터를 넣고 그 표준 범위에서 검색한 뒤 병합한다.
    비교 모드에서도 전체 컬렉션을 한 번 검색하지 않고 A → B 순서로 각각 근거를 확보한다. (기획 6절)"""
    sources, seen = [], set()

    def add(source):
        if source and _dedupe_key(source) not in seen:
            seen.add(_dedupe_key(source))
            sources.append(source)

    cfg, items = settings()["retrieval"], load_items()
    bases = {e: PurePosixPath(items[e]["source_path"]).stem for e in state["eip_ids"]}
    for eip_id in state["eip_ids"]:
        add(_metadata_source(eip_id))
        base = bases[eip_id]
        head = specification_head(eip_id, base)  # 메타데이터처럼 검색 없이 항상 넣는다
        add(_chunk_source(head) if head else None)
        vectors = embeddings().embed_documents(_queries_for(eip_id, state))
        partners = tuple(b for e, b in bases.items() if e != eip_id)  # 비교 모드: 상대 원문은 상대 쪽 근거다
        for doc, _distance in search_scoped(vectors, eip_id, base, cfg["top_k_original"], cfg["top_k_related"],
                                            exclude_doc_ids=partners):
            prev = previous_chunk(doc)
            add(_chunk_source(prev) if prev else None)
            add(_chunk_source(doc))

    for number, source in enumerate(sources, start=1):
        source["number"] = number
    return {"sources": sources}


def _context(sources: list[dict]) -> str:
    return "\n\n".join(
        f"[근거 {s['number']}] ({s['source_type']}) {s['title']} › {s['section_path']}\n{s['text']}"
        for s in sources
    )


def _grouped_context(eip_ids: list[str], sources: list[dict]) -> str:
    """비교 모드: 근거를 표준별 묶음으로 나눠 어느 표준의 근거인지 분명히 한다."""
    blocks = []
    for eip_id in eip_ids:
        group = [s for s in sources if s["eip_id"] == eip_id]
        name = next((s["title"] for s in group if s["source_type"] == SOURCE_TYPE_METADATA), eip_id)
        blocks.append(f"=== {name}의 근거 ===\n" + (_context(group) or "(없음)"))
    return "\n\n".join(blocks)


def _title(eip_id: str, sources: list[dict]) -> str:
    return next((s["title"] for s in sources if s["eip_id"] == eip_id and s["source_type"] == SOURCE_TYPE_METADATA),
                eip_id)


def generate(state: RAGState) -> dict:
    sources, eip_ids = state.get("sources", []), state["eip_ids"]
    history = [{"role": m["role"], "content": strip_citations(m["content"])}
               for m in state.get("history", [])[-HISTORY_TURNS:]]
    if len(eip_ids) == 2:
        system, model = COMPARE_SYSTEM, settings()["gms"].get("compare_chat_model")
        user = COMPARE_USER.format(first=_title(eip_ids[0], sources), second=_title(eip_ids[1], sources),
                                   context=_grouped_context(eip_ids, sources), question=state["question"])
    else:
        system, model = ANSWER_SYSTEM, None
        targets = "\n".join(_title(e, sources) for e in eip_ids)
        user = ANSWER_USER.format(targets=targets, context=_context(sources) or "(없음)", question=state["question"])
    messages = [{"role": "system", "content": system}, *history, {"role": "user", "content": user}]
    return {"answer": chat_model(model).invoke(messages).content.strip()}


@lru_cache
def graph():
    builder = StateGraph(RAGState)
    builder.add_node("retrieve", retrieve)
    builder.add_node("generate", generate)
    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "generate")
    builder.add_edge("generate", END)
    return builder.compile()


def ask(eip_ids: list[str], question: str, history: list[dict] | None = None,
        queries: dict[str, list[str]] | None = None) -> RAGState:
    return graph().invoke({"eip_ids": eip_ids, "question": question, "history": history or [],
                           "queries": queries or {}})
