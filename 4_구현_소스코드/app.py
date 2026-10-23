"""EIP·ERC 표준 탐색기 — Streamlit 화면. 교육생배포용 step7 골격에서 이어 썼다.

    streamlit run app.py

화면 구성
    사이드바   색인 현황, 보기 선택(표준 하나 질의응답 / 두 표준 비교), 표준 선택, 대화 지우기
    본문       선택한 표준(또는 두 표준)의 정보와 의존 관계, 채팅
    질문 처리  관련 문서 수집(진행 표시) → retrieve → generate → 인용한 근거만 표시

오류 추적 정보는 화면에 보이지 않고 data/logs/app.log 에만 남는다. (NF2004)
"""
import json
import logging
import re

import streamlit as st

from config import MissingKeyError, gms_key, path, settings

LOG_PATH = path("data/logs/app.log")
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=LOG_PATH, level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("app")

SOURCE_BADGE = {"메타데이터": "gray", "표준 원문": "blue", "공식 개발 문서": "green", "토론": "orange"}
DEPENDENT_PREVIEW = 8
MODE_SINGLE, MODE_COMPARE, MODE_EXPLORE = "표준 하나 질의응답", "두 표준 비교", "자연어로 표준 찾기"
MODE_GUIDE = "사용 안내 (처음이라면)"
GUIDE_DOC = "docs/사용설명서.md"  # 사용 안내 화면은 이 문서의 절을 그대로 보여 준다
# 따라 해 보기: (제목, 할 일, 실행 방법, 정상이라면). 모두 이미 수집한 질문이라 바로 답한다.
TUTORIAL = [
    ("① 표준 하나에 질문하기", "ERC-721에 “tokenURI는 꼭 구현해야 하나요?”를 묻습니다.",
     ("ask", "721", "tokenURI는 꼭 구현해야 하나요?"),
     "“아니요”로 시작하고, tokenURI가 든 메타데이터 확장이 **선택**(OPTIONAL)이라고 답합니다. "
     "근거를 펼치면 파란 ‘표준 원문’ 근거에 *The metadata extension is OPTIONAL* 문장이 있습니다."),
    ("② 문서에 없는 것 물어보기", "ERC-20에 “오늘 서울 날씨는 어때?”를 묻습니다.",
     ("ask", "20", "오늘 서울 날씨는 어때?"),
     "지어내지 않고 “제공된 문서에서 확인되지 않습니다”라고 답하며, ‘답변에 인용된 근거가 없습니다’ 안내가 나옵니다."),
    ("③ 두 표준 비교하기", "ERC-721과 ERC-1155에서 여러 토큰을 한 번에 보내는 기능을 비교합니다.",
     ("pair", "721", "1155", "여러 토큰을 한 번에 보내는 기능은 두 표준에서 어떻게 다른가요?"),
     "의존 관계에 ERC-165가 나오고, 비교표에서 ERC-721은 **확인되지 않음**, ERC-1155는 **필수**(`safeBatchTransferFrom`)입니다. "
     "칸마다 근거 번호가 붙습니다."),
    ("④ 문장으로 표준 찾기", "“NFT를 기간을 정해 빌려주는 기능에 쓸 수 있는 Final 표준”을 찾습니다.",
     ("explore", "NFT를 기간을 정해 빌려주는 기능에 쓸 수 있는 Final 표준"),
     "**ERC-4907 (Rental NFT)** 카드가 Final 배지와 함께 나옵니다. ‘이 표준으로 질문하기’를 누르면 그 표준 대화로 넘어갑니다."),
]
CONDITION_LABELS = {"status": "상태", "category": "분류", "type": "유형", "numbers": "관련 번호"}

# 첫 화면 바로가기와 예시. 예시 질문은 이미 수집한 질문이라 바로 답한다.
QUICK_PICKS = {"20": "대체 가능한 토큰의 기본 인터페이스 — 잔액·전송·승인",
               "721": "NFT(대체 불가능 토큰)의 소유·전송 인터페이스",
               "1155": "여러 종류의 토큰을 한 컨트랙트에서 다루는 멀티 토큰"}
EXAMPLE_QUESTIONS = [("721", "tokenURI는 꼭 구현해야 하나요?"),
                     ("20", "name, symbol, decimals 함수는 꼭 있어야 하나요?"),
                     ("4907", "NFT를 빌려줄 때 사용 기간이 끝나면 사용자 권한은 어떻게 되나요?"),
                     ("4844", "blob 데이터를 일정 기간 뒤에 지우도록 한 이유가 뭔가요? 논의된 반론도 있었나요?")]
COMPARE_PICKS = [("721", "1155", "여러 토큰을 한 번에 보내는 기능은 두 표준에서 어떻게 다른가요?"),
                 ("20", "777", "토큰을 받는 쪽에 전송을 알리는 방식은 두 표준에서 어떻게 다른가요?"),
                 ("4626", "7540", "입금과 출금 요청을 처리하는 방식은 두 표준에서 어떻게 다른가요?")]
EXPLORE_EXAMPLES = ["ERC-4626을 확장한 볼트 표준",
                    "NFT를 기간을 정해 빌려주는 기능에 쓸 수 있는 Final 표준",
                    "2023년 이후에 나온, 일반 계정(EOA)에 코드를 설정하는 Core 표준"]
EXPLORE_STEPS = [(":material/rule:", "① 조건 나누기", "문장을 명시 조건(상태·분류·유형·작성 연도·번호)과 의미 조건(기능·용도)으로 나눕니다."),
                 (":material/manage_search:", "② 후보 검색", "의미 조건으로 메타데이터 색인 356건에서 후보를 찾고, 명시 조건에 맞지 않는 후보를 뺍니다."),
                 (":material/fact_check:", "③ 선별·재확인", "남은 후보를 설명과 대조해 고르고, 고른 표준도 명시 조건을 한 번 더 확인해 카드로 보여 줍니다.")]
FEATURES = [(":material/forum:", MODE_SINGLE, "표준을 골라 질문하면 원문 근거 번호와 함께 답합니다. 인용한 근거를 펼쳐 원문 절로 바로 갈 수 있습니다."),
            (":material/compare_arrows:", MODE_COMPARE, "두 표준의 필수·조건부 필수·선택 요구사항을 근거와 함께 표로 비교하고 의존 관계를 보여 줍니다."),
            (":material/travel_explore:", MODE_EXPLORE, "기능·용도와 상태·분류·작성 연도를 문장으로 적으면 맞는 표준을 카드로 골라 줍니다.")]

LOGO, ICON = path("static/eth-logo.png"), path("static/eth-icon.png")
st.set_page_config(page_title="EIP·ERC 표준 탐색기", page_icon=str(ICON), layout="wide")
st.html(path("assets/theme.css"))  # 테마 장식. 기본 색·글꼴은 .streamlit/config.toml
st.logo(str(LOGO), size="large", icon_image=str(ICON))


# ── 시작 전 점검: 데이터·키·색인이 없으면 할 일을 안내하고 멈춘다 (F2012) ──────────────

def stop_with(kind: str, message: str, command: str | None = None) -> None:
    getattr(st, kind)(message)
    if command:
        st.code(command, language="bash")
    st.stop()


if not path(settings()["data"]["eips_path"]).exists():
    stop_with("error", "표준 메타데이터 파일(data/eips.json)이 없습니다. 먼저 수집 스크립트를 실행하세요.",
              "python data_prep/eips.py")

try:
    gms_key()
except MissingKeyError:
    stop_with("error", "GMS_KEY가 설정되지 않았습니다. 프로젝트 폴더의 .env 파일에 GMS_KEY=발급받은_키 를 넣고 다시 실행하세요.")

# 키를 확인한 뒤에 불러온다. 이 모듈들은 임베딩·LLM 클라이언트를 만들 때 키를 읽는다.
from data_prep.collect import collect, load_items  # noqa: E402
from rag.citations import cited_sources  # noqa: E402
from rag.graph import ask  # noqa: E402
from services.compare import collect_both, conversation_key, relations  # noqa: E402
from services.explore import explore  # noqa: E402
from vectorstore.store import count, document_store, metadata_store  # noqa: E402

try:
    METADATA_COUNT = count(metadata_store())
except Exception:
    log.exception("메타데이터 색인 확인 실패")
    METADATA_COUNT = 0
if METADATA_COUNT == 0:
    stop_with("warning", "메타데이터 색인이 비어 있습니다. 색인 스크립트를 실행한 뒤 새로고침하세요.",
              "python scripts/build_index.py")

try:
    DOCUMENT_COUNT = count(document_store())
except Exception:
    # 벡터 색인 파일이 손상되면 여기서 실패한다(예: 한글 경로에 Chroma 를 두었을 때. config.chroma_dir 참고).
    log.exception("문서 색인 확인 실패")
    stop_with("error", "원문·관련 문서 색인을 읽지 못했습니다. 앱을 끈 뒤 아래 명령으로 문서 색인을 다시 만드세요. "
                       "수집 이력에 있는 문서를 다시 받아 색인합니다.", "python scripts/rebuild_documents.py")

ITEMS = load_items()
SOURCE_DATE = min(s["collected_at"][:10] for s in
                  json.loads(path(settings()["data"]["eips_path"]).read_text(encoding="utf-8"))["sources"])
OPTIONS = sorted(ITEMS, key=int)


def label(eip_id: str) -> str:
    it = ITEMS[eip_id]
    return f"{it['display_name']} · {it['title']}"


def pick(eip_id: str) -> None:
    """다른 곳(바로가기·의존 관계 버튼)에서 선택 표준을 바꾼다. 비교 화면에서 누르면 그 표준의 질의응답으로 간다.
    콜백은 다음 실행 전에 돌기 때문에 위젯의 key 값을 바꿔도 된다 (plus_widget_key.py 참고)."""
    st.session_state.mode = MODE_SINGLE
    st.session_state.eip_id = eip_id


def ask_example(eip_id: str, question: str) -> None:
    """예시 질문 버튼: 그 표준을 고르고, 다음 실행에서 대화 입력처럼 처리할 질문을 남긴다."""
    pick(eip_id)
    st.session_state.pending_question = (eip_id, question)


def pick_pair(a: str, b: str, question: str) -> None:
    """자주 비교하는 조합 버튼: 두 표준을 고르고 예시 질문을 남긴다."""
    st.session_state.mode = MODE_COMPARE
    st.session_state.cmp_a, st.session_state.cmp_b = a, b
    st.session_state.pending_question = (conversation_key(a, b), question)


def set_mode(mode: str) -> None:
    st.session_state.mode = mode


def explore_example(text: str) -> None:
    """탐색 예시 버튼: 찾는 조건 칸을 채우고 바로 찾게 한다."""
    st.session_state.explore_text = text
    st.session_state.explore_auto = True


def run_tutorial(action: tuple) -> None:
    """따라 해 보기 버튼: 그 단계의 화면으로 가서 질문(또는 탐색)까지 실행한다."""
    kind, *args = action
    if kind == "ask":
        ask_example(*args)
    elif kind == "pair":
        pick_pair(*args)
    else:
        set_mode(MODE_EXPLORE)
        explore_example(*args)


def clear_chat(chat_key: str) -> None:
    st.session_state.chats.pop(chat_key, None)


def render_sources(answer: str, sources: list[dict]) -> None:
    """답변이 실제로 인용한 근거만 보여 준다. 인용이 없으면 그 사실을 안내한다. (F2008)"""
    used = cited_sources(answer, sources)
    if not used:
        st.caption(":material/info: 답변에 인용된 근거가 없습니다.")
        return
    with st.expander(f"답변에 사용한 근거 {len(used)}건 (검색된 근거 {len(sources)}건 중)"):
        for s in used:
            color = SOURCE_BADGE.get(s["source_type"], "gray")
            st.markdown(f"**[근거 {s['number']}]** :{color}-badge[{s['source_type']}] "
                        f"{s['title']} › {s['section_path']} · [원문]({s['url']})")
            excerpt = " ".join(s["text"].split())
            st.caption(excerpt[:220] + ("…" if len(excerpt) > 220 else ""))


def render_collection(runs: list[dict]) -> str:
    """수집 결과를 진행 영역 안에 적고, 진행 영역 제목으로 쓸 한 줄 요약을 돌려준다."""
    fetched = [f for r in runs for f in r["fetched"]]
    for r in runs:
        if r["queries"]:
            st.caption(f"{ITEMS[r['eip_id']]['display_name']} 검색어: " + " · ".join(r["queries"]))
    for f in fetched:
        st.write(f"· {f['title']} ({f['source_type']})")
    if any(r["search_failed"] or r["failed"] for r in runs):
        st.warning("일부 외부 출처에 연결하지 못했습니다. 확보한 문서로만 답합니다.")
    if fetched:
        return f"관련 문서 {len(fetched)}건을 새로 확보했습니다"
    if all(r["skipped"] for r in runs):
        return "이미 수집한 문서로 답합니다"
    return "새로 고른 관련 문서가 없어 표준 원문으로 답합니다"


def answer_question(eip_ids: list[str], chat_key: str, question: str, history: list[dict]) -> None:
    # ① 관련 문서 수집. 첫 질문은 원문·관련 문서를 받느라 수십 초 걸릴 수 있어 단계를 보여 준다.
    queries = {}
    with st.status("관련 문서를 찾고 있습니다…", expanded=True) as status:
        def on_step(step: str) -> None:
            status.update(label=f"{step}…")
            st.write(step)
        try:
            runs = (collect_both(*eip_ids, question, history, on_step=on_step) if len(eip_ids) == 2
                    else [collect(eip_ids[0], question, history, on_step=on_step)])
            queries = {r["eip_id"]: r["queries"] for r in runs}
            status.update(label=render_collection(runs), state="complete", expanded=False)
        except Exception:
            log.exception("관련 문서 수집 실패 eip=%s", eip_ids)
            status.update(label="문서 수집 중 문제가 생겨 이미 확보한 문서로 답합니다", state="error", expanded=False)

    # ② retrieve → generate (두 표준이면 비교 모드)
    with st.spinner("비교표를 만드는 중…" if len(eip_ids) == 2 else "답변을 만드는 중…"):
        try:
            result = ask(eip_ids, question, history, queries)
        except Exception:
            log.exception("답변 생성 실패 eip=%s", eip_ids)
            st.error("답변을 만들지 못했습니다. 네트워크와 GMS 키를 확인한 뒤 다시 시도해 주세요.")
            return

    answer = result["answer"]
    sources = [{k: s[k] for k in ("number", "source_type", "title", "section_path", "url", "text")}
               for s in result["sources"]]
    st.markdown(answer)
    render_sources(answer, sources)
    st.session_state.chats[chat_key].append({"role": "assistant", "content": answer, "sources": sources})


def chat(eip_ids: list[str], chat_key: str, placeholder: str) -> None:
    """대화 기록을 다시 그리고(근거 포함), 새 질문을 처리한다. 대화는 chat_key 별로 따로 저장한다. (F2009)"""
    messages = st.session_state.chats.setdefault(chat_key, [])
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant":
                render_sources(message["content"], message.get("sources", []))

    question = st.chat_input(placeholder)
    pending = st.session_state.get("pending_question")
    if not question and pending and pending[0] == chat_key:  # 예시 질문 버튼으로 들어온 질문
        question = st.session_state.pop("pending_question")[1]
    if question:
        history = [{"role": m["role"], "content": m["content"]} for m in messages]
        messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            answer_question(eip_ids, chat_key, question, history)


def dependency_buttons(ids: list[str], key_prefix: str, limit: int | None = None) -> None:
    if not ids:
        st.caption("없음")
    for n in ids[:limit]:
        if n in ITEMS:
            st.button(label(n), on_click=pick, args=(n,), key=f"{key_prefix}-{n}")
        else:
            st.caption(f"EIP-{n} (Final·Review 밖이라 목록에 없음)")
    if limit and len(ids) > limit:
        st.caption(f"외 {len(ids) - limit}개")


# ── 사이드바 ────────────────────────────────────────────────────────────────

if "chats" not in st.session_state:
    st.session_state.chats = {}  # 대화 키(표준 번호 또는 비교 조합) → 대화 목록. 서로 섞이지 않는다 (F2009)

with st.sidebar:
    st.title("EIP·ERC 표준 탐색기")
    st.caption("원문 근거로 답하는 이더리움 표준 안내")

    with st.container(border=True):
        st.markdown("**색인 현황**")
        st.markdown(f"표준 메타데이터 **{METADATA_COUNT}건**")
        st.markdown(f"원문·관련 문서 청크 **{DOCUMENT_COUNT}개**")
        st.caption(f"표준 원문 기준일 {SOURCE_DATE}")

    mode = st.radio("보기", (MODE_SINGLE, MODE_COMPARE, MODE_EXPLORE, MODE_GUIDE), key="mode")
    search_help = "표준 번호(예: 721)나 영어 제목의 일부(예: NFT, Token, Vault)로 찾을 수 있습니다."
    if mode == MODE_GUIDE:
        st.caption("블록체인을 몰라도 쓸 수 있게, 기본 용어와 따라 해 보기, 점검 방법을 모았습니다.")
    elif mode == MODE_EXPLORE:
        st.caption("기능·용도와 상태·분류·작성 연도를 문장으로 적으면 맞는 표준을 골라 카드로 보여 줍니다. "
                   "카드를 누르면 그 표준의 대화로 이어집니다.")
    elif mode == MODE_SINGLE:
        eip_id = st.selectbox("질문할 표준", options=OPTIONS, format_func=label, index=None,
                              key="eip_id", placeholder="번호나 제목으로 검색", help=search_help)
        st.button("이 표준의 대화 지우기", on_click=clear_chat, args=(eip_id,), disabled=eip_id is None,
                  width="stretch")
    else:
        a = st.selectbox("표준 A", options=OPTIONS, format_func=label, index=None, key="cmp_a",
                         placeholder="번호나 제목으로 검색", help=search_help)
        b = st.selectbox("표준 B", options=OPTIONS, format_func=label, index=None, key="cmp_b",
                         placeholder="번호나 제목으로 검색", help=search_help)
        ready = a is not None and b is not None and a != b
        st.button("이 비교의 대화 지우기", on_click=clear_chat, args=(conversation_key(a, b) if ready else "",),
                  disabled=not ready, width="stretch")
        st.caption("비교 대화는 두 표준 조합마다 따로 저장됩니다")
    st.caption("출처: ethereum/EIPs·ERCs (CC0), ethereum.org (CC BY 4.0), Ethereum Magicians (CC BY-NC-SA 3.0)")


# ── 본문: 사용 안내 (처음 쓰는 분·점검하는 분) ──────────────────────────────

def guide_section(number: str) -> str:
    """사용설명서의 ‘## {number}. …’ 절 본문. 앱 화면과 문서가 같은 글을 쓰게 한다."""
    text = path(GUIDE_DOC).read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(number)}\. [^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


if mode == MODE_GUIDE:
    st.title("사용 안내")
    st.caption(f"블록체인을 몰라도 쓰고 점검할 수 있게 만든 안내입니다. 같은 내용이 `{GUIDE_DOC}`에 있습니다.")
    intro, try_it, check, faq = st.tabs(["3분 소개 · 용어", "따라 해 보기", "점검하는 분께", "자주 묻는 질문"])
    with intro:
        st.markdown(guide_section("1"))
        st.subheader("꼭 알아 둘 용어")
        st.markdown(guide_section("2"))
    with try_it:
        st.caption("버튼을 누르면 그 화면으로 가서 질문까지 실행합니다. 답변 문장은 매번 조금 달라질 수 있습니다. "
                   "‘정상이라면’에 적은 핵심이 같으면 정상입니다.")
        for i, (title, todo, action, expected) in enumerate(TUTORIAL):
            with st.container(border=True):
                st.markdown(f"#### {title}")
                st.markdown(todo)
                st.markdown(f"**정상이라면** {expected}")
                st.button("실행해 보기", key=f"tutorial-{i}", on_click=run_tutorial, args=(action,),
                          icon=":material/play_arrow:", type="primary")
    with check:
        st.markdown(guide_section("4"))
    with faq:
        st.markdown(guide_section("5"))
    st.stop()


# ── 본문: 자연어로 표준 찾기 (F2011) ───────────────────────────────────────

def explained_conditions(cond: dict) -> str:
    parts = [f"{CONDITION_LABELS[k]} = {', '.join(cond[k])}" for k in CONDITION_LABELS if cond.get(k)]
    if cond.get("created_from") or cond.get("created_to"):
        parts.append(f"작성 연도 {cond.get('created_from') or ''}~{cond.get('created_to') or ''}")
    return " · ".join(parts) or "없음"


def render_card(eip_id: str, reason: str) -> None:
    it = ITEMS[eip_id]
    with st.container(border=True):
        st.markdown(f":blue-badge[{it['status']}] :gray-badge[{it['category'] or it['type']}] "
                    f":gray-badge[작성 {it['created']}]" + (f" :gray-badge[requires {it['requires']}]" if it["requires"] else ""))
        st.markdown(f"**{it['display_name']} · {it['title']}**")
        summary = it["description"] or (it["abstract"] or {}).get("text", "")
        if summary:
            st.caption(f"원문 설명 · {summary[:200]}{'…' if len(summary) > 200 else ''}")
        st.markdown(f"**선정 이유** {reason}")
        st.button("이 표준으로 질문하기", on_click=pick, args=(eip_id,), key=f"card-{eip_id}")


if mode == MODE_EXPLORE:
    st.title("자연어로 표준 찾기")
    with st.form("explore_form"):
        text = st.text_input("찾는 조건", placeholder="예: NFT를 기간을 정해 빌려주는 기능에 쓸 수 있는 Final 표준",
                             key="explore_text")
        submitted = st.form_submit_button("찾기", icon=":material/search:")
    st.caption("예시로 찾아보기")
    for col, (i, example) in zip(st.columns(len(EXPLORE_EXAMPLES)), enumerate(EXPLORE_EXAMPLES)):
        col.button(example, key=f"explore-example-{i}", on_click=explore_example, args=(example,), width="stretch")
    if (submitted or st.session_state.pop("explore_auto", False)) and text.strip():
        with st.status("조건에 맞는 표준을 찾고 있습니다…", expanded=True) as status:
            def on_explore_step(step: str) -> None:
                status.update(label=f"{step}…")
                st.write(step)
            try:
                st.session_state.explore_result = explore(text.strip(), on_step=on_explore_step)
                status.update(label="탐색을 마쳤습니다", state="complete", expanded=False)
            except Exception:
                log.exception("자연어 탐색 실패")
                st.session_state.explore_result = None
                status.update(label="탐색 중 문제가 생겼습니다. 잠시 뒤 다시 시도해 주세요.", state="error", expanded=False)

    result = st.session_state.get("explore_result")
    if not result:
        st.subheader("이렇게 찾습니다")
        for col, (icon, title, desc) in zip(st.columns(len(EXPLORE_STEPS)), EXPLORE_STEPS):
            with col.container(border=True):
                st.markdown(f"#### {icon} {title}")
                st.caption(desc)
    if result:
        cond = result["conditions"]
        if result["direct"]:
            st.caption(f"‘{result['text']}’과(와) 번호가 일치하는 표준입니다.")
        elif cond:
            st.info(f"**명시 조건** {explained_conditions(cond)}  \n**의미 조건** {cond['semantic_ko'] or '없음'}  \n"
                    f"메타데이터 색인에서 후보 {len(result['candidates'])}개를 검색한 뒤 조건에 맞는 표준만 골랐습니다.")
        if cond and cond["unsupported_status"] and not cond["status"]:
            st.warning(f"이 서비스는 Final·Review 상태의 표준만 다룹니다. "
                       f"요청한 상태({', '.join(cond['unsupported_status'])})의 표준은 찾을 수 없습니다.")
        elif not result["selected"]:
            st.info("조건에 맞는 표준을 찾지 못했습니다. 조건을 넓혀 다시 찾아 보세요.")
        else:
            st.subheader(f"조건에 맞는 표준 {len(result['selected'])}개")
            cols = st.columns(2)
            for i, s in enumerate(result["selected"]):
                with cols[i % 2]:
                    render_card(s["eip_id"], s["reason"])
        if result["excluded"]:
            with st.expander(f"검색됐지만 조건과 맞지 않아 뺀 후보 {len(result['excluded'])}개"):
                for e in result["excluded"]:
                    st.markdown(f"- {label(e['eip_id'])} — {e['reason']}")
    st.stop()


# ── 본문: 두 표준 비교 (F2010) ─────────────────────────────────────────────

if mode == MODE_COMPARE:
    if a is None or b is None:
        st.title("두 표준 비교")
        st.info("왼쪽에서 비교할 표준 A와 B를 고르세요. 두 표준의 필수·선택 요구사항과 의존 관계를 원문 근거로 비교합니다.")
        st.subheader("자주 비교하는 조합")
        for col, (x, y, question) in zip(st.columns(len(COMPARE_PICKS)), COMPARE_PICKS):
            with col.container(border=True):
                st.markdown(f"#### {ITEMS[x]['display_name']} ↔ {ITEMS[y]['display_name']}")
                st.caption(f"{ITEMS[x]['title']} · {ITEMS[y]['title']}")
                st.markdown(f"“{question}”")
                st.button("이 조합으로 비교하기", key=f"pair-{x}-{y}", on_click=pick_pair, args=(x, y, question),
                          icon=":material/compare_arrows:", width="stretch")
        st.stop()
    if a == b:
        st.title("두 표준 비교")
        st.warning("서로 다른 두 표준을 고르세요.")
        st.stop()

    st.caption("표준 비교 및 의존 관계 확인")
    st.title(f"{ITEMS[a]['display_name']} ↔ {ITEMS[b]['display_name']}")
    rel = relations(a, b)
    with st.expander("의존 관계", expanded=True):
        notes = []
        if rel["a_requires_b"]:
            notes.append(f"{ITEMS[a]['display_name']}은(는) {ITEMS[b]['display_name']}을(를) 요구합니다.")
        if rel["b_requires_a"]:
            notes.append(f"{ITEMS[b]['display_name']}은(는) {ITEMS[a]['display_name']}을(를) 요구합니다.")
        for note in notes:
            st.markdown(note)
        left, right = st.columns(2)
        with left:
            st.markdown("**두 표준이 함께 요구하는 표준**")
            dependency_buttons(rel["shared_requires"], f"shared-{a}-{b}")
        with right:
            st.markdown(f"**두 표준을 함께 요구하는 Final·Review 표준 {len(rel['required_by_both'])}개**")
            dependency_buttons(rel["required_by_both"], f"both-{a}-{b}", DEPENDENT_PREVIEW)
        st.caption("의존 관계는 각 표준 원문의 requires 필드로 계산했습니다.")

    chat([a, b], conversation_key(a, b), "두 표준의 차이를 물어보세요 (예: 반드시 구현해야 하는 것을 비교해 줘)")
    st.stop()


# ── 본문: 표준 하나 질의응답 ─────────────────────────────────────────────────

def home_hero() -> None:
    """첫 화면 머리: 서비스 소개와 색인 규모. 로고는 static/ 에서 받는다(config.toml enableStaticServing)."""
    st.html(f"""
<div class="eth-hero">
  <div class="eth-hero-text">
    <div class="eth-eyebrow">EIP · ERC STANDARD EXPLORER</div>
    <div class="eth-hero-title">이더리움 표준을<br><span class="eth-grad">원문 근거</span>로 읽다</div>
    <p class="eth-lead">Final·Review 상태의 EIP·ERC 표준을 고르고 질문하면, 표준 원문과 ethereum.org 개발 문서,
    Ethereum Magicians 토론에서 근거를 찾아 번호를 붙여 답합니다.</p>
    <div class="eth-chips">
      <span class="eth-chip"><b>{METADATA_COUNT}</b>표준</span>
      <span class="eth-chip"><b>{DOCUMENT_COUNT:,}</b>근거 청크</span>
      <span class="eth-chip"><b>3</b>문서 출처</span>
      <span class="eth-chip">원문 기준일 <b>{SOURCE_DATE}</b></span>
    </div>
  </div>
  <div class="eth-hero-art"><img src="app/static/eth-logo.png" alt=""></div>
</div>""")


if eip_id is None:
    home_hero()
    st.button("처음이신가요? 블록체인을 몰라도 되는 3분 사용 안내", key="guide-cta", on_click=set_mode,
              args=(MODE_GUIDE,), type="primary", icon=":material/school:")
    st.info("왼쪽에서 질문할 표준을 고르거나, 아래 카드와 예시 질문으로 바로 시작하세요.")

    st.subheader("이렇게 쓸 수 있어요")
    for col, (icon, mode_name, desc) in zip(st.columns(len(FEATURES)), FEATURES):
        with col.container(border=True):
            st.markdown(f"#### {icon} {mode_name}")
            st.caption(desc)
            if mode_name == MODE_SINGLE:
                st.button("ERC-721로 시작하기", key="feature-single", on_click=pick, args=("721",),
                          icon=":material/arrow_forward:")
            else:
                st.button("시작하기", key=f"feature-{mode_name}", on_click=set_mode, args=(mode_name,),
                          icon=":material/arrow_forward:")

    st.subheader("자주 찾는 표준")
    for col, (n, desc) in zip(st.columns(len(QUICK_PICKS)), QUICK_PICKS.items()):
        it = ITEMS[n]
        with col.container(border=True):
            st.markdown(f":blue-badge[{it['status']}] :gray-badge[{it['category'] or it['type']}] "
                        f":gray-badge[작성 {it['created']}]")
            st.markdown(f"#### {it['display_name']}")
            st.caption(it["title"])
            st.markdown(desc)
            st.button("이 표준으로 질문하기", on_click=pick, args=(n,), width="stretch", key=f"quick-{n}",
                      icon=":material/chat:")

    st.subheader("이런 질문을 해 보세요")
    cols = st.columns(2)
    for i, (n, question) in enumerate(EXAMPLE_QUESTIONS):
        cols[i % 2].button(f"{ITEMS[n]['display_name']} · {question}", key=f"example-{i}", on_click=ask_example,
                           args=(n, question), icon=":material/bolt:", width="stretch")
    st.stop()

item = ITEMS[eip_id]
st.caption(" · ".join(filter(None, [item["type"], item["category"]])))
st.title(f"{item['display_name']} · {item['title']}")
st.markdown(f":blue-badge[{item['status']}] :gray-badge[작성 {item['created']}] "
            f":gray-badge[{item['repository']}] [원문 열기]({item['url']})")
if item["description"]:
    st.markdown(item["description"])

with st.expander("의존 관계", expanded=False):
    left, right = st.columns(2)
    with left:
        st.markdown("**이 표준이 요구하는 표준 (requires)**")
        dependency_buttons(item["requires_ids"], f"req-{eip_id}")
    with right:
        st.markdown(f"**이 표준을 요구하는 Final·Review 표준 {len(item['required_by'])}개**")
        dependency_buttons(item["required_by"], f"dep-{eip_id}", DEPENDENT_PREVIEW)

chat([eip_id], eip_id, f"{item['display_name']}에 대해 궁금한 점을 물어보세요")
