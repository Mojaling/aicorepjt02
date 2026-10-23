"""설정값을 바꿨을 때의 차이를 직접 확인한다 (체크리스트 5번 청크 설정, 6번 Top-k).

    python scripts/verify_settings.py

① 청크 크기·중복 길이를 바꿔 가며 ERC-721 원문을 **임시 색인**에 실제로 색인하고 청크 수를 비교한다.
   실제 색인(CHROMA_DIR)은 건드리지 않는다.
② 같은 질문에 원문 Top-k 를 3과 6으로 바꿔 retrieve 를 실행하고 근거 목록을 나란히 출력한다.
색인을 읽고 쓰므로 앱을 끈 상태에서 실행한다.
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vectorstore.store as store  # noqa: E402
from config import chroma_dir, settings  # noqa: E402
from data_prep.collect import load_items  # noqa: E402
from data_prep.sources import fetch_original  # noqa: E402
from rag.graph import retrieve  # noqa: E402

CHUNK_SETTINGS = [(500, 100), (1000, 200), (1500, 300)]
QUESTION = "tokenURI는 꼭 구현해야 하나요?"


def rechunk() -> None:
    print("① 청크 설정을 바꿔 ERC-721 원문을 임시 색인에 색인")
    doc = fetch_original(load_items()["721"])
    chunking = settings()["chunking"]
    saved_cfg, saved_dir = dict(chunking), os.environ.get("CHROMA_DIR")
    os.environ["CHROMA_DIR"] = tempfile.mkdtemp(prefix="eip_rechunk_")
    store.collection.cache_clear()
    print(f"   임시 색인: {chroma_dir()} (실제 색인은 그대로)")
    try:
        for size, overlap in CHUNK_SETTINGS:
            chunking.update(chunk_size=size, chunk_overlap=overlap)
            added = store.index_document(doc, "721")
            in_store = len(store.indexed_chunks("721", doc["doc_id"]))
            print(f"   청크 {size:>5}자 / 중복 {overlap:>3}자 → 색인한 청크 {added:>3}개 (색인에 남은 청크 {in_store}개)")
    finally:
        chunking.clear()
        chunking.update(saved_cfg)
        if saved_dir is None:
            os.environ.pop("CHROMA_DIR", None)
        else:
            os.environ["CHROMA_DIR"] = saved_dir
        store.collection.cache_clear()
    print("   같은 문서를 다시 색인하면 이전 청크를 지우고 넣으므로, 남은 청크 수가 그 설정의 청크 수와 같다.\n")


def top_k() -> None:
    cfg = settings()["retrieval"]
    saved = cfg["top_k_original"]
    print(f"② 같은 질문(ERC-721 · “{QUESTION}”)에 원문 Top-k 를 바꿔 근거 목록 비교 (실제 색인: {chroma_dir()})")
    lists = {}
    try:
        for k in (3, 6):
            cfg["top_k_original"] = k
            lists[k] = retrieve({"eip_ids": ["721"], "question": QUESTION})["sources"]
    finally:
        cfg["top_k_original"] = saved
    keys = {k: {s["chunk_id"] for s in v} for k, v in lists.items()}
    for k, sources in lists.items():
        print(f"   [Top-k {k}] 근거 {len(sources)}건")
        for s in sources:
            mark = "  ← Top-k 6에서 추가" if k == 6 and s["chunk_id"] not in keys[3] else ""
            print(f"      [근거 {s['number']:>2}] ({s['source_type']}) {s['title'][:40]} › {s['section_path']}{mark}")
    print(f"   Top-k 6에서 새로 들어온 근거 {len(keys[6] - keys[3])}건")


if __name__ == "__main__":
    rechunk()
    top_k()
