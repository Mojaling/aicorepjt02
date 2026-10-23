"""검증 4.1 데이터와 색인, 4.2 청크 설정 (F2001·F2002·F2005).

    python tests/check_index.py
"""
import json

from _common import ROOT, check, summary

from config import settings
from data_prep.sources import fetch_original
from vectorstore.store import count, index_metadata, metadata_store, metadata_text, split_document

data = json.loads((ROOT / "data/eips.json").read_text(encoding="utf-8"))
items = data["items"]
ids = [it["eip_id"] for it in items]

# F2001 항목 적재
check("항목 수 약 100건 이상", len(items) >= 100, f"{len(items)}건")
check("Final·Review 상태만", {it["status"] for it in items} <= {"Final", "Review"},
      str(dict((s, sum(it['status'] == s for it in items)) for s in ("Final", "Review"))))
check("번호 중복 없음", len(ids) == len(set(ids)))
by_id = {it["eip_id"]: it for it in items}
text = metadata_text(by_id["721"])
check("항목 1건의 색인 텍스트에 제목·상태·요약·의존 표준이 들어감",
      all(k in text for k in ("Non-Fungible Token Standard", "상태: Final", "요약(", "의존 표준: EIP-165")))
print(text, "\n")

# F2002 메타데이터 색인
before = count(metadata_store())
check("로드한 항목 수 = 색인 건수", before == len(items), f"색인 {before}건")
after = index_metadata(items)
check("색인을 다시 실행해도 건수가 늘지 않음", after == before, f"{before} → {after}")

# F2005 청크 크기·중복 길이를 바꾸면 청크 수가 달라짐 (나누기만 하고 색인하지 않음)
doc = fetch_original(by_id["721"])
check("원문 본문 해시가 eips.json 과 같음", doc["hash_matches_metadata"])
cfg = settings()["chunking"]
saved = dict(cfg)
counts = {}
for size, overlap in ((500, 100), (1000, 200), (1500, 300)):
    cfg.update(chunk_size=size, chunk_overlap=overlap)
    chunks = split_document(doc, "721")
    counts[(size, overlap)] = len(chunks)
    if (size, overlap) == (saved["chunk_size"], saved["chunk_overlap"]):
        verbatim = all(c.page_content.split("\n", 1)[1] in doc["text"] for c in chunks)
cfg.update(saved)
check("설정에 따라 ERC-721 청크 수가 달라짐", len(set(counts.values())) == len(counts),
      " · ".join(f"{s}/{o}: {n}개" for (s, o), n in counts.items()))
check("청크 본문이 원문 그대로임 (현재 설정)", verbatim)

summary()
