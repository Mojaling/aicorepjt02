"""선택한 표준의 공식 원문을 받아 청킹하고 eip_documents 에 색인한다.

    python scripts/index_originals.py 20 721 1155          # 이미 같은 본문·설정으로 색인했으면 건너뜀
    python scripts/index_originals.py 721 --force          # 다시 받아 다시 색인

질문 때는 data_prep/collect.py 가 같은 일을 자동으로 한다. 이 스크립트는 미리 색인해 둘 때 쓴다.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import MissingKeyError, settings  # noqa: E402
from data_prep.collect import ensure_original, load_items  # noqa: E402
from vectorstore.store import count, document_store  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="+", help="표준 번호 (예: 20 721 1155)")
    parser.add_argument("--force", action="store_true", help="이미 색인했어도 다시 받아 색인")
    args = parser.parse_args()

    items = load_items()
    cfg = settings()["chunking"]
    print(f"청크 크기 {cfg['chunk_size']}자 · 중복 {cfg['chunk_overlap']}자")
    try:
        for eip_id in args.ids:
            item = items.get(eip_id)
            if not item:
                print(f"{eip_id}: eips.json 에 없는 번호라 건너뜀")
                continue
            r = ensure_original(item, force=args.force)
            if r["status"] == "이미 색인됨":
                print(f"{item['display_name']}: 같은 본문·설정으로 이미 색인되어 다시 받지 않음")
                continue
            if not r["hash_matches_metadata"]:
                print(f"{item['display_name']}: 경고 — 본문 해시가 eips.json 과 다름")
            print(f"{item['display_name']}: 청크 {r['chunks']}개 색인")
        print(f"eip_documents 전체 청크 {count(document_store())}개")
    except MissingKeyError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
