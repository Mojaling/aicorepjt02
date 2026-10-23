"""두 컬렉션(eip_metadata, eip_documents)의 생성·조회, 청킹, 색인.

eip_metadata 는 표준당 한 개의 검색 텍스트를 담고, ID를 eip-{번호}로 고정해
다시 색인해도 덮어쓰기만 일어나게 한다. (F2002)
eip_documents 는 원문을 제목 구조로 나눈 뒤 설정한 크기로 다시 나눈 청크를 담는다.
청크 ID는 `관련항목번호:문서ID:순번`이라 여러 항목이 같은 문서를 모아도 서로 덮어쓰지 않는다. (F2005)
"""
import re
from functools import lru_cache

import numpy as np
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import chroma_dir, gms_key, settings

SOURCE_TYPE_METADATA = "메타데이터"


def embeddings() -> OpenAIEmbeddings:
    cfg = settings()["gms"]
    return OpenAIEmbeddings(
        model=cfg["embedding_model"],
        api_key=gms_key(),
        base_url=cfg["base_url"],
        # 토큰 배열 대신 문자열 그대로 보낸다. 짧은 검색 텍스트라 길이 분할이 필요 없다.
        check_embedding_ctx_length=False,
    )


@lru_cache
def collection(name: str) -> Chroma:
    """컬렉션 객체는 한 번 만들어 재사용한다. Streamlit 은 화면을 다시 그릴 때마다 코드를 처음부터 실행한다."""
    cfg = settings()["vectorstore"]
    return Chroma(
        collection_name=cfg[name],
        embedding_function=embeddings(),
        persist_directory=str(chroma_dir()),
        collection_metadata={"hnsw:space": "cosine"},
    )


def metadata_store() -> Chroma:
    return collection("metadata_collection")


def count(store: Chroma) -> int:
    return store._collection.count()


def metadata_text(item: dict) -> str:
    """항목 1건을 하나의 검색 텍스트로 만든다. 원문에 없는 값은 줄을 만들지 않는다. (F2001)"""
    lines = [
        f"{item['display_name']}: {item['title']}",
        f"상태: {item['status']} · 유형: {item['type'] or '-'} · 분류: {item['category'] or '-'}",
    ]
    if item["description"]:
        lines.append(f"설명: {item['description']}")
    if item["abstract"]:
        lines.append(f"요약({item['abstract']['section']}): {item['abstract']['text']}")
    if item["topics"]:
        lines.append(f"주제: {', '.join(item['topics'])}")
    if item["requires"]:
        lines.append(f"의존 표준: {item['requires'].replace(',', ', ')}")
    return "\n".join(lines)


def metadata_document(item: dict) -> Document:
    # Chroma 메타데이터는 문자열·숫자·불리언만 받으므로 없는 값은 빈 문자열로 둔다.
    meta = {
        "eip_id": item["eip_id"],
        "display_name": item["display_name"],
        "title": item["title"] or "",
        "status": item["status"],
        "type": item["type"] or "",
        "category": item["category"] or "",
        "created": item["created"] or "",
        "requires": item["requires"] or "",
        "topics": ",".join(item["topics"]),
        "url": item["url"],
        "source_type": SOURCE_TYPE_METADATA,
        "collected_at": item["collected_at"],
        "revision": item["revision"] or "",
    }
    return Document(page_content=metadata_text(item), metadata=meta)


def search_metadata(query: str, k: int) -> list[Document]:
    return metadata_store().similarity_search(query, k=k)


def index_metadata(items: list[dict]) -> int:
    """메타데이터를 색인하고 색인 후 건수를 돌려준다. 같은 ID는 덮어쓴다."""
    store = metadata_store()
    docs = [metadata_document(it) for it in items]
    store.add_documents(docs, ids=[f"eip-{it['eip_id']}" for it in items])
    return count(store)


# ── 원문·관련 문서 (eip_documents) ─────────────────────────────────────────

HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
SKIP_SECTIONS = {"copyright"}  # 라이선스 문구뿐이라 근거가 되지 않고 검색 상위를 차지한다
CHUNK_FORMAT = 2  # 청크 본문 형식이 바뀌면 올린다. 형식이 다른 청크는 '색인 안 됨'으로 보고 다시 색인한다


def document_store() -> Chroma:
    return collection("document_collection")


def markdown_sections(text: str) -> list[tuple[list[str], str]]:
    """제목(#~####) 단위로 (제목 경로, 본문)을 나눈다. 코드 블록 안의 #은 제목으로 보지 않는다.
    줄 들여쓰기와 빈 줄은 그대로 둔다. 인용과 함수 선언 경계를 지키기 위해서다."""
    sections, stack, lines, in_code = [], [], [], False  # stack: (제목 수준, 제목)

    def flush():
        body = "\n".join(lines).strip("\n")
        if body.strip():
            sections.append(([title for _, title in stack], body))
        lines.clear()

    for line in text.splitlines():
        if FENCE.match(line):
            in_code = not in_code
        m = None if in_code else HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, m.group(2)))  # {#앵커} 표기는 split_document 에서 분리한다
            continue
        lines.append(line)
    flush()
    return sections


def heading_parts(raw: str) -> tuple[str, str]:
    """제목과 앵커. `## 소개 {#introduction}`처럼 앵커가 적혀 있으면 그것을 쓰고(ethereum.org),
    없으면 eips.ethereum.org 형식(소문자, 공백→-, 기호 제거)으로 만든다."""
    m = re.search(r"\s*\{#([^}]*)\}$", raw)
    if m:
        return raw[: m.start()], m.group(1)
    slug = re.sub(r"[^\w\s-]", "", raw.lower())
    return raw, re.sub(r"\s+", "-", slug.strip())


def chunk_settings() -> tuple[int, int]:
    cfg = settings()["chunking"]
    return cfg["chunk_size"], cfg["chunk_overlap"]


def split_document(doc: dict, related_eip: str) -> list[Document]:
    """문서를 제목 구조로 나누고, 긴 절은 설정한 청크 크기·중복 길이로 다시 나눈다.
    빈 줄을 먼저 경계로 써서 함수 설명과 선언이 한 청크에 남도록 한다."""
    size, overlap = chunk_settings()
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap,
                                              separators=["\n\n", "\n", " ", ""])
    anchor_format = doc.get("anchor_format", "{url}#{anchor}")
    chunks = []
    for raw_path, body in markdown_sections(doc["text"]):
        parts = [heading_parts(h) for h in raw_path]
        if parts and parts[-1][0].strip().lower() in SKIP_SECTIONS:
            continue
        section_path = " › ".join(title for title, _ in parts) or "(제목 없음)"
        url = anchor_format.format(url=doc["url"], anchor=parts[-1][1]) if parts else doc["url"]
        for piece in splitter.split_text(body):
            index = len(chunks)
            chunks.append(Document(
                # 절 경로를 앞에 붙여, 제목이 없는 청크도 어느 절인지 검색에 드러나게 한다.
                # 문서 제목은 붙이지 않는다. 검색은 표준 범위로 좁혀서 하므로 제목은 구분에 도움이 안 되고,
                # 짧은 청크에서는 제목이 임베딩을 지배해 어떤 질문에도 가깝게 나오기 때문이다.
                page_content=f"{section_path}\n{piece}",
                metadata={
                    "chunk_id": f"{related_eip}:{doc['doc_id']}:{index}",
                    "chunk_index": index,
                    "related_eip": related_eip,
                    "doc_eip": doc.get("doc_eip") or "",
                    "doc_id": doc["doc_id"],
                    "title": doc["title"],
                    "section_path": section_path,
                    "url": url,
                    "source_type": doc["source_type"],
                    "license": doc.get("license", ""),
                    "lang": doc.get("lang", "en"),
                    "collected_at": doc["collected_at"],
                    "revision": doc.get("revision") or "",
                    "content_hash": doc["content_hash"],
                    "chunk_size": size,
                    "chunk_overlap": overlap,
                    "chunk_format": CHUNK_FORMAT,
                },
            ))
    return chunks


def _doc_filter(related_eip: str, doc_id: str) -> dict:
    return {"$and": [{"related_eip": related_eip}, {"doc_id": doc_id}]}


def indexed_chunks(related_eip: str, doc_id: str) -> list[dict]:
    return document_store()._collection.get(where=_doc_filter(related_eip, doc_id), include=["metadatas"])["metadatas"]


def indexed_text(related_eip: str, doc_id: str) -> str:
    """이미 색인한 문서의 청크 본문을 순서대로 이어 붙인다(겹치는 부분 포함). 원문을 다시 받지 않고 훑어볼 때 쓴다."""
    got = document_store()._collection.get(where=_doc_filter(related_eip, doc_id), include=["documents", "metadatas"])
    rows = sorted(zip(got["metadatas"], got["documents"]), key=lambda r: r[0]["chunk_index"])
    return "\n".join(d for _, d in rows)


def is_indexed(related_eip: str, doc_id: str, content_hash: str) -> bool:
    """같은 본문을 같은 청크 설정으로 이미 색인했으면 True. 다시 수집·색인하지 않는다. (NF2002)"""
    size, overlap = chunk_settings()
    metas = indexed_chunks(related_eip, doc_id)
    return bool(metas) and all(m["content_hash"] == content_hash and m["chunk_size"] == size
                               and m["chunk_overlap"] == overlap and m.get("chunk_format") == CHUNK_FORMAT
                               for m in metas)


def index_document(doc: dict, related_eip: str) -> int:
    """문서의 이전 청크를 지우고 새로 색인한다. 본문이나 청크 설정이 바뀌어도 오래된 청크가 남지 않는다."""
    store = document_store()
    old = store._collection.get(where=_doc_filter(related_eip, doc["doc_id"]), include=[])["ids"]
    if old:
        store._collection.delete(ids=old)
    chunks = split_document(doc, related_eip)
    store.add_documents(chunks, ids=[c.metadata["chunk_id"] for c in chunks])
    return len(chunks)


def search_documents(query: str, related_eip: str, k: int | None = None) -> list[tuple[Document, float]]:
    """선택한 표준 범위의 청크만 의미 유사도로 검색한다. (F2006)"""
    k = k or settings()["retrieval"]["top_k"]
    return document_store().similarity_search_with_score(query, k=k, filter={"related_eip": related_eip})


def _candidates(vectors: list[list[float]], where: dict, n: int) -> list[dict]:
    """검색어마다 상위 n개를 모으고, 청크마다 가장 가까운 거리와 임베딩을 남긴다."""
    col = document_store()._collection
    best: dict[str, dict] = {}
    for v in vectors:
        res = col.query(query_embeddings=[v], n_results=n, where=where,
                        include=["documents", "metadatas", "distances", "embeddings"])
        for cid, text, meta, dist, emb in zip(res["ids"][0], res["documents"][0], res["metadatas"][0],
                                              res["distances"][0], res["embeddings"][0]):
            if cid not in best or dist < best[cid]["distance"]:
                best[cid] = {"doc": Document(page_content=text, metadata=meta), "distance": dist,
                             "embedding": np.asarray(emb, dtype=float)}
    return sorted(best.values(), key=lambda c: c["distance"])


def _mmr(candidates: list[dict], k: int, lambda_mult: float) -> list[dict]:
    """MMR: 질문과 가까우면서 이미 고른 청크와는 덜 겹치는 청크를 차례로 고른다. (F2014)"""
    chosen, rest = [], list(candidates)
    unit = {id(c): c["embedding"] / np.linalg.norm(c["embedding"]) for c in candidates}
    while rest and len(chosen) < k:
        def score(c):
            redundancy = max((float(unit[id(c)] @ unit[id(s)]) for s in chosen), default=0.0)
            return lambda_mult * (1 - c["distance"]) - (1 - lambda_mult) * redundancy
        best = max(rest, key=score)
        chosen.append(best)
        rest.remove(best)
    return chosen


def search_scoped(vectors: list[list[float]], related_eip: str, base_doc_id: str,
                  k_original: int, k_related: int, exclude_doc_ids: tuple[str, ...] = ()) -> list[tuple[Document, float]]:
    """여러 검색어(임베딩)로 한 표준 범위를 검색하되, 선택 표준 원문과 관련 문서의 몫을 나눈다.
    관련 문서가 많아져도 원문 핵심 청크가 밀려나지 않게 하기 위해서다.
    exclude_doc_ids 는 관련 문서 몫에서 뺄 문서다. 비교 모드에서 상대 표준의 원문을 넘긴다. 이전 질문 때 관련 문서로
    색인된 상대 원문이 이쪽 근거로 묶이면, 중복 제거 때문에 상대 표준 쪽에서 그 청크가 빠지기 때문이다.
    검색 방식은 설정의 search_type 을 따른다. similarity 는 거리순, mmr 은 후보 mmr_fetch_k 개에서 다양성을 고려해 고른다.
    원문 몫 → 관련 문서 몫 순서로 (청크, 거리)를 돌려준다."""
    cfg = settings()["retrieval"]
    scopes = (
        ({"$and": [{"related_eip": related_eip}, {"doc_id": base_doc_id}]}, k_original),
        ({"$and": [{"related_eip": related_eip}, {"doc_id": {"$nin": [base_doc_id, *exclude_doc_ids]}}]}, k_related),
    )
    out = []
    for where, k in scopes:
        if k <= 0:
            continue
        if cfg["search_type"] == "mmr":
            picked = _mmr(_candidates(vectors, where, cfg["mmr_fetch_k"]), k, cfg["mmr_lambda"])
        else:
            picked = _candidates(vectors, where, k)[:k]
        out += [(c["doc"], c["distance"]) for c in picked]
    return out


def specification_head(related_eip: str, base_doc_id: str) -> Document | None:
    """선택 표준 원문의 Specification 절 첫 청크. EIP-1 형식상 이 절 첫머리에 핵심 MUST 문장이 온다
    (예: ERC-1155 ‘MUST implement all of the functions in the ERC1155 interface’).
    절에 본문 없이 곧바로 하위 절이 오면 첫 하위 절의 첫 청크를 쓴다
    (예: EIP-7702 ‘Specification › Parameters’ 표의 `SET_CODE_TX_TYPE = 0x04`)."""
    got = document_store()._collection.get(
        where={"$and": [{"related_eip": related_eip}, {"doc_id": base_doc_id}]}, include=["documents", "metadatas"])
    # Specification 절과 그 하위 절의 청크. 청크 순번은 문서 순서라 가장 앞 청크가
    # 본문이 있으면 본문 첫 청크, 없으면 첫 하위 절의 첫 청크다.
    rows = [(m, d) for m, d in zip(got["metadatas"], got["documents"])
            if "Specification" in m["section_path"].split(" › ")]
    if not rows:
        return None
    meta, text = min(rows, key=lambda r: r[0]["chunk_index"])
    return Document(page_content=text, metadata=meta)


def previous_chunk(doc: Document) -> Document | None:
    """같은 절의 바로 앞 청크. 함수 선언과 그 필수성 문장이 다른 청크로 나뉜 경우를 보완한다.
    예: ERC-721의 `tokenURI()` 선언 청크와 ‘메타데이터 확장은 OPTIONAL’ 문장 청크."""
    m = doc.metadata
    if m["chunk_index"] == 0:
        return None
    prev_id = f"{m['related_eip']}:{m['doc_id']}:{m['chunk_index'] - 1}"
    got = document_store()._collection.get(ids=[prev_id], include=["documents", "metadatas"])
    if not got["ids"] or got["metadatas"][0]["section_path"] != m["section_path"]:
        return None
    return Document(page_content=got["documents"][0], metadata=got["metadatas"][0])
