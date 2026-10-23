"""data/eips.json 의 표준 메타데이터를 eip_metadata 컬렉션에 색인한다.

    python scripts/build_index.py            # 색인 (다시 실행해도 건수가 늘지 않는다)
    python scripts/build_index.py --show 721 # 항목 1건의 색인 텍스트 출력 (검증 4.1)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import MissingKeyError, path, settings  # noqa: E402
from vectorstore.store import count, index_metadata, metadata_store, metadata_text  # noqa: E402


def load_items() -> list[dict]:
    eips_path = path(settings()["data"]["eips_path"])
    if not eips_path.exists():
        sys.exit(f"{eips_path} 가 없습니다. 먼저 python data_prep/eips.py 를 실행하세요.")
    return json.loads(eips_path.read_text(encoding="utf-8"))["items"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--show", metavar="번호", help="색인 텍스트를 출력할 표준 번호")
    args = parser.parse_args()

    items = load_items()
    if args.show:
        item = next((it for it in items if it["eip_id"] == args.show), None)
        if not item:
            sys.exit(f"{args.show}번 표준이 eips.json 에 없습니다.")
        print(metadata_text(item))
        return

    try:
        before = count(metadata_store())
        after = index_metadata(items)
    except MissingKeyError as e:
        sys.exit(str(e))
    print(f"로드한 항목 {len(items)}건 · 색인 전 {before}건 → 색인 후 {after}건")


if __name__ == "__main__":
    main()
