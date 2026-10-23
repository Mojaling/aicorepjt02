"""답변 본문의 [근거 N] 표기를 찾아, 실제로 인용한 근거만 골라낸다. (F2008)

모델은 [근거 2, 5] 외에 [근거 3, 근거 2], [근거 2-4] 처럼도 쓴다. 대괄호 안의 번호와 범위를 모두 읽는다.
"""
import re

CITE_PATTERN = re.compile(r"\[근거[^\]]*\]")
RANGE = re.compile(r"(\d+)\s*[-~]\s*(\d+)")
NOT_FOUND_PATTERN = re.compile(r"확인되지\s*않|확인할\s*수\s*없|확인할\s*(수\s*있는\s*)?근거[가는]?\s*없|근거가\s*없")


def cited_numbers(answer: str) -> set[int]:
    numbers = set()
    for group in CITE_PATTERN.findall(answer):
        for a, b in RANGE.findall(group):
            numbers.update(range(int(a), int(b) + 1))
        numbers.update(int(n) for n in re.findall(r"\d+", RANGE.sub("", group)))
    return numbers


def says_not_found(answer: str) -> bool:
    """답변이 근거 부족(확인되지 않음)을 밝혔는지."""
    return bool(NOT_FOUND_PATTERN.search(answer))


def cited_sources(answer: str, sources: list[dict]) -> list[dict]:
    """답변이 인용한 근거만 번호 순으로 돌려준다. 인용이 없으면 빈 목록."""
    numbers = cited_numbers(answer)
    return [s for s in sources if s["number"] in numbers]


def invalid_citations(answer: str, sources: list[dict]) -> set[int]:
    """근거 목록에 없는 번호. 비어 있어야 정상이다."""
    return cited_numbers(answer) - {s["number"] for s in sources}


def strip_citations(text: str) -> str:
    """이전 대화를 다시 넘길 때 옛 근거 번호를 지운다. 번호는 질문마다 새로 매기기 때문이다."""
    return CITE_PATTERN.sub("", text)
