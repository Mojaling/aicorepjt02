"""GMS 채팅 모델과 JSON 응답 처리."""
import json
import re
from functools import lru_cache

from langchain_openai import ChatOpenAI

from config import gms_key, settings


@lru_cache
def chat_model(model: str | None = None) -> ChatOpenAI:
    """model 을 주지 않으면 설정의 chat_model 을 쓴다."""
    cfg = settings()["gms"]
    return ChatOpenAI(model=model or cfg["chat_model"], api_key=gms_key(), base_url=cfg["base_url"])


def invoke_json(messages: list[dict], model: str | None = None) -> dict:
    """JSON 객체 하나를 돌려받는다. 앞뒤에 다른 글이 섞여 오면 가장 바깥 {...}만 읽는다."""
    text = chat_model(model).bind(response_format={"type": "json_object"}).invoke(messages).content
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError("LLM 응답에서 JSON을 찾지 못했습니다.")
        return json.loads(m.group(0))
