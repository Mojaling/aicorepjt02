"""검증 4.3 답변과 근거 (F2006·F2007·F2008, NF2001).

    python tests/check_answers.py

근거가 있는 질문은 정답 문장이 든 청크를 실제로 인용했는지, 문서에 없는 질문은 확인되지 않는다고 답했는지 본다.
"""
import re
import time

from _common import check, summary

from config import settings
from rag.citations import cited_numbers, cited_sources, invalid_citations, says_not_found
from rag.graph import ask, graph, retrieve

EVIDENCE = [
    ("721", "tokenURI는 꼭 구현해야 하나요?", r"metadata extension\*\* is OPTIONAL"),
    ("721", "안전 전송을 받으려면 지갑은 무엇을 구현해야 하나요?", r"wallet interface|onERC721Received"),
    ("20", "name, symbol, decimals 함수는 꼭 있어야 하나요?", r"OPTIONAL - This method"),
    ("20", "0개 토큰을 보내도 Transfer 이벤트를 발생시켜야 하나요?", r"Transfers of 0 values MUST"),
    ("1155", "여러 토큰을 한 번에 전송하는 함수가 있나요?", r"safeBatchTransferFrom"),
    ("1155", "메타데이터 URI 확장은 필수인가요?", r"ERC1155Metadata_URI"),
]
NOT_IN_DOCS = [
    ("721", "ERC-721 NFT를 마켓에서 팔 때 수수료는 몇 퍼센트인가요?"),
    ("20", "USDT는 ERC-20 표준을 완전히 따르나요?"),
    ("1155", "ERC-1155 컨트랙트를 배포하면 가스비가 얼마나 드나요?"),
]

# LangGraph 구조
nodes = set(graph().get_graph().nodes)
check("LangGraph 가 retrieve·generate 두 노드로 구성됨", {"retrieve", "generate"} <= nodes and len(nodes - {"__start__", "__end__"}) == 2,
      " → ".join(["__start__", "retrieve", "generate", "__end__"]))

# Top-k 설정에 따라 근거 목록이 달라짐
cfg = settings()["retrieval"]
saved = cfg["top_k_original"]
lists = {}
for k in (3, 6):
    cfg["top_k_original"] = k
    lists[k] = [s["chunk_id"] for s in retrieve({"eip_ids": ["721"], "question": EVIDENCE[0][1]})["sources"]]
cfg["top_k_original"] = saved
check("원문 Top-k 를 바꾸면 근거 목록이 달라짐", lists[3] != lists[6], f"k=3: {len(lists[3])}건 · k=6: {len(lists[6])}건")

times = []
for eip, question, pattern in EVIDENCE:
    t = time.perf_counter()
    r = ask([eip], question)
    times.append(time.perf_counter() - t)
    used = cited_sources(r["answer"], r["sources"])
    types = {s["source_type"] for s in r["sources"]}
    check(f"ERC-{eip} 근거 인용 · {question}", any(re.search(pattern, s["text"]) for s in used) and not invalid_citations(r["answer"], r["sources"]),
          f"인용 {len(used)}/{len(r['sources'])}건 · 출처 유형 {sorted(types)}")

for eip, question in NOT_IN_DOCS:
    t = time.perf_counter()
    r = ask([eip], question)
    times.append(time.perf_counter() - t)
    check(f"ERC-{eip} 확인 불가 응답 · {question}", says_not_found(r["answer"]),
          f"인용 번호 {sorted(cited_numbers(r['answer'])) or '없음'}")

first = ask(["721"], EVIDENCE[0][1])
history = [{"role": "user", "content": EVIDENCE[0][1]}, {"role": "assistant", "content": first["answer"]}]
r = ask(["721"], "그럼 name()과 symbol()도 마찬가지인가요?", history)
check("이어지는 질문에서 이전 대화를 이어받음", any("interface ERC721Metadata" in s["text"] for s in cited_sources(r["answer"], r["sources"])))

check("답변 시간 (수집 제외, NF2001)", None, f"질문당 {min(times):.1f}~{max(times):.1f}초")
summary()
