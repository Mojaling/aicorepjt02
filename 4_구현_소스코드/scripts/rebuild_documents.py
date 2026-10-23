"""eip_documents 컬렉션을 지우고, 수집 이력에 있는 문서를 지금 청크 설정으로 다시 받아 색인한다.

    python scripts/rebuild_documents.py               # 수집 이력에 있는 표준의 기본 원문 + 관련 문서
    python scripts/rebuild_documents.py --extra 1155  # 수집 이력에 없지만 원문을 미리 색인해 둘 표준 추가

쓰는 경우
- 청크 크기·중복 길이를 바꾼 뒤 다시 색인할 때 (검증 4.2). 이전 설정의 청크가 남지 않는다.
- 색인 파일이 손상됐을 때 (예: 한글 경로에 Chroma 를 두었을 때. config.chroma_dir 참고).
  컬렉션을 지웠다가 다시 만들므로 앱(streamlit)을 끈 상태에서 실행한다.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import path, settings  # noqa: E402
from data_prep.collect import ensure_original, load_items  # noqa: E402
from data_prep.sources import (SOURCE_TYPE_DEVDOC, SOURCE_TYPE_DISCUSSION, SOURCE_TYPE_ORIGINAL,  # noqa: E402
                               ethorg_index, fetch_candidate)
from vectorstore.store import collection, count, document_store, index_document  # noqa: E402


def candidate_for(doc_id: str, record: dict, items: dict) -> dict:
    """수집 이력의 문서 기록으로 fetch_candidate 가 받는 후보를 다시 만든다."""
    c = {"source_type": record["source_type"], "doc_id": doc_id, "title": record["title"], "url": record["url"]}
    if record["source_type"] == SOURCE_TYPE_ORIGINAL:
        eip_id = re.search(r"\d+", doc_id).group(0)
        c["fetch"] = {"eip_id": eip_id}
    elif record["source_type"] == SOURCE_TYPE_DEVDOC:
        page = next(p for p in ethorg_index() if p["url"] == record["url"])
        c["fetch"] = {"raw_path": page["raw_path"], "lang": page["lang"]}
    elif record["source_type"] == SOURCE_TYPE_DISCUSSION:
        c["fetch"] = {"topic_id": int(re.search(r"\d+$", doc_id).group(0))}
    return c


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--extra", nargs="*", default=[], help="기본 원문을 함께 색인할 표준 번호")
    args = parser.parse_args()

    items = load_items()
    log_path = path(settings()["collection"]["log_path"])
    state = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}

    store = document_store()
    store._client.delete_collection(store._collection.name)
    collection.cache_clear()
    print("eip_documents 컬렉션을 지웠습니다.")

    cfg = settings()["chunking"]
    print(f"청크 크기 {cfg['chunk_size']}자 · 중복 {cfg['chunk_overlap']}자로 다시 색인합니다.")
    for eip_id in sorted(set(state) | set(args.extra), key=int):
        r = ensure_original(items[eip_id], force=True)
        print(f"{items[eip_id]['display_name']}: 기본 원문 청크 {r['chunks']}개")
        for doc_id, record in state.get(eip_id, {}).get("docs", {}).items():
            try:
                n = index_document(fetch_candidate(candidate_for(doc_id, record, items), items), eip_id)
                record["chunks"] = n
                print(f"   관련 문서 {doc_id}: 청크 {n}개")
            except Exception as e:
                print(f"   관련 문서 {doc_id}: 실패 ({type(e).__name__}) — 수집 이력에서 빼서 다음 질문 때 다시 수집하게 함")
                state[eip_id]["docs"].pop(doc_id)
                state[eip_id]["questions"].clear()
                state[eip_id]["queries"].clear()
    log_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"eip_documents 전체 청크 {count(document_store())}개")


if __name__ == "__main__":
    main()
