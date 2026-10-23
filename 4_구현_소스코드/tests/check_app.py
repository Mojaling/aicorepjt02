"""검증 4.4 서비스 기능과 화면 (F2008~F2012, NF2004). Streamlit AppTest 로 화면 요소를 확인한다.

    python tests/check_app.py

질문은 이미 수집한 질문을 써서 수집 단계를 건너뛴다(처음 실행이면 수집하느라 오래 걸린다).
"""
import os
import tempfile

from _common import ROOT, check, summary

from streamlit.testing.v1 import AppTest

import vectorstore.store as store

APP = str(ROOT / "app.py")


def app(timeout: int = 300) -> AppTest:
    return AppTest.from_file(APP, default_timeout=timeout).run()


def no_trace(at: AppTest) -> bool:
    return len(at.exception) == 0


# 첫 화면
at = app()
check("첫 화면: 표준 선택 안내와 바로가기", bool(at.info) and any(b.key == "quick-721" for b in at.button) and no_trace(at))
check("사이드바 색인 현황 표시", any("356건" in m.value for m in at.sidebar.markdown))

# 오류 안내 (F2012, NF2004)
saved_key = os.environ.get("GMS_KEY", "")
os.environ["GMS_KEY"] = ""
at = app()
check("GMS 키 없음 → .env 안내, 오류 추적 정보 없음", any("GMS_KEY" in e.value for e in at.error) and no_trace(at))
os.environ["GMS_KEY"] = saved_key

os.environ["CHROMA_DIR"] = tempfile.mkdtemp(prefix="eip_empty_chroma_")
store.collection.cache_clear()
at = app()
check("메타데이터 색인 없음 → 색인 명령 안내", any("build_index" in c.value for c in at.code) and no_trace(at))
del os.environ["CHROMA_DIR"]
store.collection.cache_clear()

original_count = store.count
store.count = lambda s: (_ for _ in ()).throw(RuntimeError("테스트")) if s is store.document_store() else original_count(s)
at = app()
check("문서 색인 손상 → 재구성 명령 안내, 오류 추적 정보 없음", any("rebuild_documents" in c.value for c in at.code) and no_trace(at))
store.count = original_count

# 표준 선택·질의응답·근거 표시 (F2008·F2009·F2012)
at = app()
at.button(key="quick-721").click().run()
check("바로가기로 표준 선택", at.session_state["eip_id"] == "721")
at.chat_input[0].set_value("tokenURI는 꼭 구현해야 하나요?").run()
check("질문 → 진행 영역 표시", bool(at.status), " · ".join(s.label for s in at.status))
check("답변에 인용한 근거만 펼침으로 표시", any(e.label.startswith("답변에 사용한 근거") for e in at.expander),
      " · ".join(e.label for e in at.expander if e.label.startswith("답변에")))
at.selectbox(key="eip_id").set_value("20").run()
moved = len(at.chat_message)
at.selectbox(key="eip_id").set_value("721").run()
check("표준을 바꾸면 대화가 섞이지 않음", moved == 0 and len(at.chat_message) == 2, f"ERC-20 화면 {moved}개 · ERC-721 복귀 {len(at.chat_message)}개")

# 두 표준 비교 (F2010)
at.radio(key="mode").set_value("두 표준 비교").run()
at.selectbox(key="cmp_a").set_value("721").run()
at.selectbox(key="cmp_b").set_value("721").run()
check("비교: 같은 표준을 고르면 경고", any("서로 다른" in w.value for w in at.warning))
at.selectbox(key="cmp_b").set_value("1155").run()
at.chat_input[0].set_value("여러 토큰을 한 번에 보내는 기능은 두 표준에서 어떻게 다른가요?").run()
answer = at.session_state["chats"].get("cmp:721|1155", [{}])[-1].get("content", "")
check("비교: 비교표와 근거 표시", "|" in answer and any(e.label.startswith("답변에 사용한 근거") for e in at.expander) and no_trace(at))

# 자연어 탐색 → 카드 → 대화 (F2011)
at.radio(key="mode").set_value("자연어로 표준 찾기").run()
at.text_input[0].set_value("ERC-4626을 확장한 볼트 표준")
at.button[0].click().run()
cards = [b.key for b in at.button if b.key and b.key.startswith("card-")]
check("탐색: 조건에 맞는 카드 표시", len(cards) >= 1, ", ".join(cards))
at.button(key=cards[0]).click().run()
check("카드를 누르면 그 표준의 대화로 이동", at.session_state["mode"] == "표준 하나 질의응답"
      and at.session_state["eip_id"] == cards[0].removeprefix("card-") and bool(at.chat_input))

check("모든 화면에서 오류 추적 정보 노출 없음", no_trace(at))
summary()
