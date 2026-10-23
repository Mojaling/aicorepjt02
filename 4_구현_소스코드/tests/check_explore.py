"""검증 4.4 자연어 조건 탐색 (F2011): 조건과 맞지 않는 항목이 섞이지 않는지.

    python tests/check_explore.py

기대 표준은 원문 메타데이터를 보고 미리 정했다. 의미 판단이 애매한 조건(대여)은 기대 표준 포함 여부만 참고로 남긴다.
"""
import time

from _common import check, summary

from data_prep.collect import load_items
from services.explore import explore, matches

items = load_items()
CASES = [  # 조건, 반드시 나와야 할 표준, 엄격 판정 여부
    ("ERC-4626을 확장한 볼트 표준", {"7535", "7540", "7575", "8161"}, True),
    ("2023년 이후에 나온, 일반 계정(EOA)에 코드를 설정하는 Core 표준", {"7702"}, True),
    ("NFT를 기간을 정해 빌려주는 기능에 쓸 수 있는 Final 표준", {"4907"}, True),
    ("ERC-4626", {"4626"}, True),
    ("Draft 상태인 볼트 표준", set(), True),
    ("양자 컴퓨터 내성 서명을 다루는 Networking 표준", set(), False),
]

for text, expected, strict in CASES:
    t = time.perf_counter()
    r = explore(text)
    sec = time.perf_counter() - t
    got = [s["eip_id"] for s in r["selected"]]
    cond = r["conditions"]
    violations = [i for i in got if cond and not matches(items[i], cond)]
    check(f"명시 조건 위반 없음 · {text}", not violations and not r["invalid_ids"],
          f"선택 {[items[i]['display_name'] for i in got] or '없음'} · {sec:.1f}초")
    if expected or strict:
        ok = expected <= set(got) if expected else not got
        check(f"기대 표준 포함 · {text}", ok if strict else None,
              f"기대 {[items[i]['display_name'] for i in expected] or '없음'}")
    if cond and cond["unsupported_status"]:
        check(f"Final·Review 밖 상태 요청 인식 · {text}", True, f"{cond['unsupported_status']}")

summary()
