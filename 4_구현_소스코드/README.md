# EIP·ERC 표준 탐색기

이더리움 개선 제안(EIP)과 응용 표준(ERC)을 **원문 근거로 설명하는 RAG 지식 서비스**다. SSAFY AI 코어 프로젝트 2회차(RAG 기반 도메인 지식 서비스) 과제로 만들었다.

개발자가 만들려는 기능에 맞는 표준을 찾고, 그 표준이 무엇을 반드시(MUST) 또는 선택적으로(OPTIONAL) 요구하는지, 다른 표준과 무엇이 다른지를 원문 문장과 함께 확인하도록 돕는다. 답변의 주장마다 근거 번호가 붙고, 화면은 실제로 인용한 원문 구간과 링크만 보여 준다.

- **항목:** Final·Review 상태의 EIP·ERC 356건
- **근거 문서:** 표준 원문, ethereum.org 개발 문서(한국어 우선), Ethereum Magicians 토론
- **화면:** Streamlit. 표준 하나 질의응답 · 두 표준 비교 · 자연어로 표준 찾기 · 사용 안내(처음 쓰는 사람용)

## 제출물 구성 (요구사항정의서 6장)

| 산출물 | 파일 |
|---|---|
| 1. 요구사항 정의서 | [docs/요구사항_정의서.md](docs/요구사항_정의서.md) (필수·심화 요구사항 표, 도메인 조건 충족 근거) |
| 2. RAG 파이프라인 설계문서 | [docs/RAG_파이프라인_설계문서.md](docs/RAG_파이프라인_설계문서.md) (컬렉션, 청킹, 프롬프트 세 개, Top-k를 정한 이유) |
| 3. 검증 결과 | [요구사항 대조표](docs/요구사항_대조표.md) · [테스트 결과표](docs/테스트_결과표.md) · [화면 캡처와 실행 결과](docs/화면캡처/README.md) · 상호 체크리스트 · 심화 비교([MMR 검색 비교](docs/MMR_검색_비교.md), [RAG 전후 품질 비교](docs/RAG_전후_품질비교.md), [출처별 처리 방식](docs/출처별_처리_방식.md)) |
| 4. 구현 소스코드 | `app.py` · `data_prep/`(수집) · `vectorstore/`(색인·검색, MMR) · `rag/` · `services/` · `scripts/`(색인·검증 보조, RAG 전후 비교) · `tests/` |
| 5. 셀프 체크리스트 | `2회차_셀프·상호_체크리스트.xlsx` (배포 양식에 셀프 점검 결과 기입). 원본 파일은 팀원 이름이 있어 공개 저장소에서는 뺐습니다. |
| 6. README.md | 이 문서 (실행 방법, 기능 설명, 데이터 출처와 이용 조건) |

## 빠른 시작

**준비물:** Python 3.10 이상(3.12.10에서 확인), SSAFY GMS 키.

1. 가상환경을 만들고 고정 버전 라이브러리를 설치한다.

   ```bash
   python -m venv .venv
   source .venv/Scripts/activate      # Windows Git Bash. PowerShell: .venv\Scripts\Activate.ps1 · macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. `.env.example`을 복사해 `.env`를 만들고 `GMS_KEY`를 채운다. 외부 문서 요청에 연락처를 넣으려면 `CONTACT_EMAIL`도 채운다.

3. 메타데이터를 색인한다. `data/eips.json`(356건)은 저장소에 들어 있다.

   ```bash
   python scripts/build_index.py
   ```

   표준 원문과 관련 문서는 질문할 때 자동으로 수집·색인된다. 미리 색인하려면 다음을 실행한다.

   ```bash
   python scripts/index_originals.py 20 721 1155
   ```

4. 앱을 실행한다.

   ```bash
   streamlit run app.py
   ```

## 기능

### 필수 기능 (F2001~F2012)

| 기능 | 설명 |
|---|---|
| 항목 메타데이터 적재·색인 (F2001·F2002) | 공식 저장소 원문 머리말을 파싱한 356건을 표준당 검색 텍스트 하나로 색인한다. 다시 색인해도 건수가 늘지 않는다 |
| 검색어 추출 (F2003) | 선택한 표준과 질문에서 영어 검색어를 JSON으로 뽑는다(프롬프트 1) |
| 외부 문서 수집 (F2004) | 출처별로 후보를 모으고 제목·설명만 보고 고른다(프롬프트 2). 선택 표준 원문은 항상 색인한다. 같은 질문은 다시 수집하지 않는다 |
| 외부 문서 색인 (F2005) | 제목 구조를 지키며 1,000자/200자로 나눈다. 청크 ID는 `관련표준:문서:순번` |
| 근거 검색·병합 (F2006) | 메타데이터와 Specification 첫 청크를 항상 넣고, 질문과 영어 검색어로 MMR 검색한다. 원문 6개·관련 문서 3개로 몫을 나눈다 |
| 근거 기반 답변 (F2007) | LangGraph `retrieve → generate`. 근거만 쓰고, 없으면 확인되지 않는다고 답한다(프롬프트 3) |
| 근거 표시 (F2008) | 인용한 근거만 출처 유형·절·원문 링크와 함께 보여 준다 |
| 항목 선택·질의응답 (F2009) | 표준별로 대화를 따로 저장한다 |
| 도메인 특화: 표준 비교 및 의존 관계 확인 (F2010) | 두 표준의 요구사항을 필수·조건부 필수·선택·확인되지 않음으로 비교한다. 공통 의존 표준과 두 표준을 함께 요구하는 표준도 보여 준다 |
| 조건 기반 항목 탐색 (F2011) | “ERC-4626을 확장한 볼트 표준”처럼 문장으로 찾는다. 상태·분류·작성 연도 조건을 지킨 표준만 카드로 보여 주고, 카드를 누르면 그 표준 대화로 간다 |
| 진행 상태·안내 (F2012) | 수집 단계를 보여 주고, 키 누락·색인 없음·색인 손상·외부 출처 실패를 안내한다. 오류 추적 정보는 화면에 보이지 않는다 |

### 심화 기능

| 기능 | 상태 |
|---|---|
| F2014 MMR 검색 | 적용함. 같은 조건에서 질문 8개로 유사도 검색과 비교: 서로 다른 절 72 → 81, 근거 중복도 0.515 → 0.476, 정답 근거 16 → 17/24 ([MMR 검색 비교](docs/MMR_검색_비교.md)) |
| F2016 여러 문서 출처 결합 | 표준 원문·개발 문서·토론을 함께 색인하고 근거에 출처 종류를 배지로 표시함 ([출처별 처리 방식](docs/출처별_처리_방식.md)) |
| F2015 RAG 전후 품질 비교 | 대표 질문 9개. 사실 정확성 2/9 → 6/9, 확인 가능한 근거 0/9 → 9/9 ([RAG 전후 품질 비교](docs/RAG_전후_품질비교.md)) |
| F2013 프론트엔드 직접 구현 | 아직 |

## 사용 방법

블록체인을 처음 접하는 사람이나 점검을 맡은 사람은 사이드바 **보기**에서 ‘사용 안내 (처음이라면)’를 먼저 고르면 된다. 첫 화면의 ‘3분 사용 안내’ 버튼으로도 갈 수 있다. 같은 내용이 [사용 설명서](docs/사용설명서.md)에 있다. 구성은 3분 소개와 용어, 버튼으로 실행하는 따라 해 보기, 4장 확인 항목별 점검 방법, 자주 묻는 질문이다.

사이드바의 **보기**에서 세 화면 중 하나를 고른다.

- **표준 하나 질의응답:** 표준을 고르고 질문한다. 예: ERC-721 · “tokenURI는 꼭 구현해야 하나요?” 처음 묻는 표준은 관련 문서를 수집하느라 20~30초 걸린다.
- **두 표준 비교:** 표준 A·B를 고르고 질문한다. 예: ERC-721 ↔ ERC-1155 · “여러 토큰을 한 번에 보내는 기능은 두 표준에서 어떻게 다른가요?”
- **자연어로 표준 찾기:** 조건을 문장으로 넣는다. 예: “2023년 이후에 나온, 일반 계정(EOA)에 코드를 설정하는 Core 표준”

## 데이터 준비와 색인 절차

```
① data_prep/eips.py          EIPs·ERCs 저장소 zip → 원문 머리말 파싱 → Moved 제외·번호 중복 제거
                              → Final·Review 356건 → data/eips.json
② scripts/build_index.py     eips.json → eip_metadata 컬렉션 (표준당 1청크)
③ 질문할 때 (data_prep/collect.py)
   선택 표준 원문 색인 → 검색어 추출(프롬프트 1) → 출처별 후보 검색 → 후보 선별(프롬프트 2)
   → 본문 수집 → 청킹 → eip_documents 컬렉션 (related_eip = 선택 표준)
④ rag/graph.py               retrieve(메타데이터·원문·관련 문서 검색, 병합) → generate(프롬프트 3)
```

`data/eips.json`을 새로 만들 때는 `python data_prep/eips.py`를 실행한다. 두 저장소 zip(약 95MB)을 받는다. 청크 설정을 바꾼 뒤에는 앱을 끄고 `python scripts/rebuild_documents.py`로 문서 색인을 다시 만든다.

## 프로젝트 구조

```
app.py                     Streamlit 화면
.streamlit/config.toml     화면 테마(어두운 이더리움 테마·글꼴), static/ 제공 설정
assets/theme.css           화면 장식(첫 화면 머리, 카드, 그라데이션)
static/                    로고 이미지 (app/static/ 주소로 제공)
config.yaml · config.py    설정값(모델·청크·검색) · 설정과 키 읽기
data_prep/                 수집과 도메인 데이터
  eips.py                    표준 메타데이터 수집 → data/eips.json
  sources.py                 출처별 검색·본문 받기 (표준 원문 · ethereum.org · Magicians)
  collect.py                 관련 문서 수집 흐름과 수집 이력
vectorstore/store.py       두 컬렉션, 청킹, 색인, 검색(MMR)
rag/                       프롬프트, LLM, LangGraph, 근거 번호 처리
services/                  두 표준 비교(compare.py), 자연어 탐색(explore.py)
scripts/                   색인·재구성·터미널 질의응답
tests/                     검증 스크립트 (요구사항정의서 4장)
data/                      eips.json, ethorg 문서 목록, 수집 이력·로그
docs/                      기획·검증 문서
```

## 설정 (`config.yaml`)

| 키 | 기본값 | 의미 |
|---|---|---|
| `gms.chat_model` | `gpt-5.4-nano` | 답변·검색어 추출·후보 선별 |
| `gms.compare_chat_model` · `explore_chat_model` | `gpt-5.4-mini` | 비교표 생성 · 탐색 선별 |
| `gms.embedding_model` | `text-embedding-3-small` | 임베딩 |
| `chunking.chunk_size` · `chunk_overlap` | 1000 · 200 | 청크 크기·중복 길이(자) |
| `retrieval.top_k_original` · `top_k_related` | 6 · 3 | 표준마다 원문·관련 문서에서 가져올 청크 수 |
| `retrieval.search_type` | `mmr` | `similarity` 또는 `mmr` |
| `retrieval.mmr_fetch_k` · `mmr_lambda` | 30 · 0.7 | MMR 후보 수 · 관련성 가중치 |
| `collection.max_selected` | 4 | 질문 한 번에 새로 고를 관련 문서 수 |

## 데이터·문서의 출처와 이용 조건

| 출처 | 쓰는 곳 | 이용 조건 | 지키는 것 |
|---|---|---|---|
| [ethereum/EIPs](https://github.com/ethereum/EIPs) · [ethereum/ERCs](https://github.com/ethereum/ERCs) | 항목 메타데이터, 표준 원문 | CC0 1.0 | 원문 링크 표시 |
| [ethereum.org 개발 문서](https://ethereum.org/ko/developers/docs/) | 관련 문서(한국어 우선) | 비코드 콘텐츠 CC BY 4.0 | 출처와 원문 링크 표시 |
| [Ethereum Magicians](https://ethereum-magicians.org/) | 표준 토론 | 사용자 글 CC BY-NC-SA 3.0 | 비상업 이용, 출처 표시 |

- 청크마다 라이선스를 기록하고, 화면은 짧은 발췌와 원문 링크만 보여 준다.
- 외부 요청은 1초 이상 간격을 두고, 429·5xx 응답은 `Retry-After`를 따라 다시 시도한다.
- 수집한 본문(색인)은 제출 zip에 넣지 않는다. 위 스크립트로 다시 만든다.

## 검증

요구사항정의서 4장의 확인 항목을 스크립트로 실행한다. 앱을 끈 상태에서 실행한다.

```bash
python tests/check_index.py      # 4.1 데이터·색인, 청크 설정
python tests/check_collect.py    # 4.2 문서 수집
python tests/check_answers.py    # 4.3 답변과 근거
python tests/check_compare.py    # 두 표준 비교 (기준표 대조)
python tests/check_explore.py    # 4.4 자연어 조건 탐색
python tests/check_app.py        # 4.4 화면·안내 (Streamlit AppTest)
python tests/check_security.py   # 4.7 키·모듈·외부 호출·이용 조건
python tests/check_search.py     # 4.5 유사도 검색·MMR 비교 (F2014)
```

2026-10-22 실행 결과는 통과 64 · 실패 0 · 참고 14다([테스트 결과표](docs/테스트_결과표.md)). 항목별 구현 위치는 [요구사항 대조표](docs/요구사항_대조표.md)에 있다.

RAG 사용 전후 비교(F2015)는 다음으로 실행한다. 대표 질문 9개를 RAG 없이·RAG로 답하게 해 `docs/RAG_전후_답변기록.md`에 나란히 기록한다(처음 실행은 수집 포함 약 8분). 채점은 [RAG 전후 품질 비교](docs/RAG_전후_품질비교.md)에 있다.

```bash
python scripts/compare_rag.py
```

## 주의할 점과 알려진 한계

- **한글 경로와 Chroma:** Windows에서 Chroma 색인 라이브러리는 한글이 든 경로에 벡터 색인 파일을 쓰지 못한다. 프로젝트 경로에 한글이 있으면 색인은 자동으로 `%LOCALAPPDATA%\eip-explorer\chroma`에 저장된다. 다른 곳에 두려면 `.env`의 `CHROMA_DIR`을 쓴다. 색인 폴더 안의 파일은 직접 지우지 않는다.
- **넓은 비교 질문:** “반드시 구현할 것과 선택 사항을 모두 비교”처럼 넓은 질문은 일부 항목을 ‘확인되지 않음’으로 남긴다. 기능 하나를 짚은 비교 질문이 더 정확하다.
- **의미 판단의 변동:** 자연어 탐색과 후보 선별은 경계가 애매한 조건에서 실행마다 고르는 표준이 달라질 수 있다. 상태·분류·작성 연도 조건은 코드로 다시 확인하므로 어기지 않는다.
- **시간:** 새 표준의 첫 질문은 20~30초, 새 비교 질문은 약 50초 걸린다(문서 수집·색인).
- **실행 중 재구성 금지:** `scripts/rebuild_documents.py`는 문서 컬렉션을 지웠다가 다시 만든다. 앱을 끄고 실행한다.

## 문서

- [사용 설명서](docs/사용설명서.md): 처음 쓰는 사람·점검하는 사람을 위한 안내 (용어, 따라 해 보기, 확인 항목별 점검 방법)
- [요구사항 정의서](docs/요구사항_정의서.md): 도메인 조건 충족 근거, 기능·비기능 요구사항 표 (제출용)
- [RAG 파이프라인 설계문서](docs/RAG_파이프라인_설계문서.md): 컬렉션 구조, 수집·청킹·색인 흐름, 검색 병합, 프롬프트, 설정값을 정한 이유 (제출용)
- [RAG 전후 품질 비교](docs/RAG_전후_품질비교.md) · [답변 기록](docs/RAG_전후_답변기록.md): F2015 (제출용)
- [MMR 검색 비교](docs/MMR_검색_비교.md) · [검색 방식 비교 기록](docs/검색방식_비교기록.md): F2014 (제출용)
- [출처별 처리 방식](docs/출처별_처리_방식.md): F2016, 출처마다 수집·청킹을 달리한 이유 (제출용)
- [화면 캡처](docs/화면캡처/README.md): 4장 확인 항목을 증명하는 화면 15장과 출력 2개 (제출용)
- [셀프 체크리스트](docs/셀프_체크리스트.md): 4장 항목별 통과·실패·미확인 (초안)
- [구현 기획](docs/EIP_ERC_표준탐색기_구현기획.md): 설계, 결정 이유, 겪은 문제
- [요구사항 대조표](docs/요구사항_대조표.md) · [테스트 결과표](docs/테스트_결과표.md) · [요구사항 기준표](docs/요구사항_기준표.md)
- [예상 완성 화면](docs/예상완성화면/README.md): 구현 전 화면 시안
