"""외부 문서 출처별 검색(search)과 본문 받기(fetch).

출처 세 가지 (기획 2절):
- 표준 원문: ethereum/EIPs·ERCs 원본 Markdown. eips.json 에 기록한 커밋으로 받는다.
- 공식 개발 문서: ethereum.org 개발 문서. 한국어 번역이 있으면 한국어를 쓴다.
- 토론: Ethereum Magicians (Discourse 검색 API).
호출 사이에 1초 이상 쉬고, 429·5xx 는 Retry-After 를 따라 다시 요청한다. (NF2006)
"""
import datetime as dt
import hashlib
import html
import json
import re
import time
from pathlib import PurePosixPath
from urllib.parse import urlparse

import requests

from config import path, settings
from data_prep.eips import USER_AGENT, parse_front_matter

SOURCE_TYPE_ORIGINAL = "표준 원문"
SOURCE_TYPE_DEVDOC = "공식 개발 문서"
SOURCE_TYPE_DISCUSSION = "토론"

LICENSES = {
    SOURCE_TYPE_ORIGINAL: "CC0-1.0",
    SOURCE_TYPE_DEVDOC: "CC-BY-4.0",
    SOURCE_TYPE_DISCUSSION: "CC-BY-NC-SA-3.0",
}

MIN_INTERVAL = 1.0
MAX_RETRIES = 3

ETHORG_REPO = "ethereum/ethereum-org-website"
ETHORG_BRANCH = "dev"
ETHORG_DOCS = {  # 언어: (상위 폴더, 화면 주소 접두어)
    "en": ("public/content/developers", "https://ethereum.org/en/developers/docs/"),
    "ko": ("public/content/translations/ko/developers", "https://ethereum.org/ko/developers/docs/"),
}
MAGICIANS = "https://ethereum-magicians.org"

STOPWORDS = {"the", "and", "for", "with", "of", "to", "in", "a", "an", "on", "is", "are", "be", "by",
             "how", "what", "when", "does", "do", "ethereum", "eip", "erc", "standard", "vs"}

_last_request = 0.0


def polite_get(url: str, **params) -> requests.Response:
    global _last_request
    wait = 2.0
    for _ in range(MAX_RETRIES):
        delay = MIN_INTERVAL - (time.monotonic() - _last_request)
        if delay > 0:
            time.sleep(delay)
        _last_request = time.monotonic()
        r = requests.get(url, params=params or None, headers={"User-Agent": USER_AGENT}, timeout=30)
        if r.status_code == 200:
            r.encoding = "utf-8"
            return r
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(float(r.headers.get("Retry-After") or wait))
            wait *= 2
            continue
        r.raise_for_status()
    raise RuntimeError(f"요청이 계속 실패했습니다: {url}")


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", text.lower()) if t and t not in STOPWORDS}


# ── 표준 원문 ───────────────────────────────────────────────────────────────

def fetch_original(item: dict) -> dict:
    """eips.json 항목 1건의 공식 원문 본문(머리말 제외)과 출처 정보를 돌려준다."""
    raw_url = f"https://raw.githubusercontent.com/{item['repository']}/{item['revision']}/{item['source_path']}"
    _, body = parse_front_matter(polite_get(raw_url).text)
    content_hash = _hash(body)
    return {
        "doc_id": PurePosixPath(item["source_path"]).stem,
        "doc_eip": item["eip_id"],
        "title": f"{item['display_name']}: {item['title']}",
        "url": item["url"],
        "raw_url": raw_url,
        "text": body,
        "source_type": SOURCE_TYPE_ORIGINAL,
        "license": LICENSES[SOURCE_TYPE_ORIGINAL],
        "revision": item["revision"],
        "content_hash": content_hash,
        "hash_matches_metadata": content_hash == item["content_hash"],
        "collected_at": _now(),
    }


# ── ethereum.org 개발 문서 ──────────────────────────────────────────────────

def _github_api(url: str) -> dict | list:
    return polite_get(f"https://api.github.com/repos/{ETHORG_REPO}/{url}").json()


def ethorg_index(refresh: bool = False) -> list[dict]:
    """개발 문서 목록(언어·경로·제목·설명). 처음 한 번만 만들고 data/ethorg_docs.json 에 저장한다.

    경로는 GitHub API 4회로 받는다. 후보 선별 프롬프트가 제목과 설명을 보고 판단할 수 있도록,
    후보로 쓸 문서(한국어 번역이 있으면 한국어)의 머리말 제목·설명도 이때 한 번 받아 둔다. 본문은 저장하지 않는다.
    """
    index_path = path(settings()["collection"]["ethorg_index_path"])
    if index_path.exists() and not refresh:
        return json.loads(index_path.read_text(encoding="utf-8"))["pages"]
    pages = []
    for lang, (parent, url_prefix) in ETHORG_DOCS.items():
        docs = next(x for x in _github_api(f"contents/{parent}?ref={ETHORG_BRANCH}") if x["name"] == "docs")
        tree = _github_api(f"git/trees/{docs['sha']}?recursive=1")
        for node in tree["tree"]:
            if node["path"].endswith("index.md"):
                slug = node["path"][: -len("index.md")].rstrip("/")
                pages.append({"lang": lang, "slug": slug, "url": url_prefix + (slug + "/" if slug else ""),
                              "raw_path": f"{parent}/docs/{node['path']}"})
    ko_slugs = {p["slug"] for p in pages if p["lang"] == "ko"}
    for p in pages:
        if p["lang"] == "ko" or p["slug"] not in ko_slugs:
            raw = f"https://raw.githubusercontent.com/{ETHORG_REPO}/{ETHORG_BRANCH}/{p['raw_path']}"
            meta, _ = parse_front_matter(polite_get(raw).text)
            p["title"], p["description"] = (meta or {}).get("title", ""), (meta or {}).get("description", "")
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps({"collected_at": _now(), "pages": pages}, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    return pages


def search_ethorg(queries: list[str], limit: int) -> list[dict]:
    """검색어와 문서 경로의 단어가 겹치는 정도로 후보를 고른다. 한국어 번역이 있으면 한국어 문서를 후보로 낸다."""
    pages = ethorg_index()
    ko_slugs = {p["slug"] for p in pages if p["lang"] == "ko"}
    query_tokens = set().union(*(tokens(q) for q in queries))
    scored = []
    for p in pages:
        if p["lang"] == "en" and p["slug"] in ko_slugs:
            continue
        overlap = query_tokens & tokens(p["slug"])
        score = sum(2 if t.isdigit() else 1 for t in overlap)
        if score:
            scored.append((score, p))
    scored.sort(key=lambda x: -x[0])
    return [{
        "source_type": SOURCE_TYPE_DEVDOC,
        "doc_id": f"ethorg-{p['lang']}-" + (p["slug"].replace("/", "-") or "index"),
        "title": f"ethereum.org · {p.get('title') or p['slug'] or 'docs'}",
        "description": f"{'한국어' if p['lang'] == 'ko' else '영어'} 문서 (developers/docs/{p['slug']}). "
                       + (p.get("description") or ""),
        "url": p["url"],
        "fetch": {"raw_path": p["raw_path"], "lang": p["lang"]},
    } for _, p in scored[:limit]]


def fetch_ethorg(candidate: dict) -> dict:
    raw = f"https://raw.githubusercontent.com/{ETHORG_REPO}/{ETHORG_BRANCH}/{candidate['fetch']['raw_path']}"
    meta, body = parse_front_matter(polite_get(raw).text)
    meta = meta or {}
    title = meta.get("title") or candidate["title"]
    return {
        "doc_id": candidate["doc_id"],
        "doc_eip": "",
        "title": f"ethereum.org: {title}",
        "url": candidate["url"],
        "raw_url": raw,
        "text": body,
        "source_type": SOURCE_TYPE_DEVDOC,
        "license": LICENSES[SOURCE_TYPE_DEVDOC],
        "lang": candidate["fetch"]["lang"],
        "revision": "",
        "content_hash": _hash(body),
        "collected_at": _now(),
    }


# ── Ethereum Magicians 토론 ─────────────────────────────────────────────────

def magicians_topic_id(url: str | None) -> int | None:
    """discussions-to 주소가 Magicians 토론이면 토론 번호를 돌려준다."""
    if not url or urlparse(url).netloc != "ethereum-magicians.org":
        return None
    m = re.search(r"/t/(?:[^/]+/)?(\d+)", url)
    return int(m.group(1)) if m else None


def _topic_candidate(topic_id: int, title: str, description: str) -> dict:
    return {
        "source_type": SOURCE_TYPE_DISCUSSION,
        "doc_id": f"magicians-{topic_id}",
        "title": f"Ethereum Magicians · {title}",
        "description": description,
        "url": f"{MAGICIANS}/t/{topic_id}",
        "fetch": {"topic_id": topic_id},
    }


def search_magicians(queries: list[str], limit: int) -> list[dict]:
    found, blurbs = {}, {}
    for q in queries:
        data = polite_get(f"{MAGICIANS}/search.json", q=q).json()
        for post in data.get("posts", []):
            blurbs.setdefault(post["topic_id"], post.get("blurb", ""))
        for topic in data.get("topics", [])[:limit]:
            found.setdefault(topic["id"], topic)
    return [_topic_candidate(t["id"], t["title"], f"게시글 {t.get('posts_count', '?')}개 · " +
                             re.sub(r"\s+", " ", blurbs.get(t["id"], ""))[:200])
            for t in list(found.values())[:limit]]


def discussion_candidate(item: dict) -> dict | None:
    """선택한 표준의 공식 토론 링크(discussions-to)가 Magicians 이면 후보로 만든다."""
    topic_id = magicians_topic_id(item.get("discussions_to"))
    if topic_id is None:
        return None
    return _topic_candidate(topic_id, f"{item['display_name']} 공식 토론",
                            f"{item['display_name']} 원문이 공식 토론 장소로 지정한 스레드(discussions-to). "
                            "제안 배경, 설계 선택의 이유, 검토 중 나온 반론이 담긴다")


def _post_text(cooked: str) -> str:
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</pre>", "\n", cooked)
    text = re.sub(r"(?i)<li[^>]*>", "- ", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def fetch_magicians(candidate: dict) -> dict:
    """토론의 앞 게시글(설정의 개수까지)을 게시글마다 절로 나눈 Markdown 으로 받는다."""
    cfg = settings()["collection"]
    topic_id = candidate["fetch"]["topic_id"]
    data = polite_get(f"{MAGICIANS}/t/{topic_id}.json").json()
    posts = data["post_stream"]["posts"][: cfg["magicians_max_posts"]]
    body = "\n\n".join(f"### 게시글 {p['post_number']} {{#{p['post_number']}}}\n{_post_text(p['cooked'])}"
                       for p in posts)[: cfg["max_doc_chars"]]
    return {
        "doc_id": candidate["doc_id"],
        "doc_eip": "",
        "title": f"Ethereum Magicians: {data['title']}",
        "url": f"{MAGICIANS}/t/{data['slug']}/{topic_id}",
        "anchor_format": "{url}/{anchor}",  # Discourse 게시글 주소는 /t/슬러그/번호/게시글번호
        "text": body,
        "source_type": SOURCE_TYPE_DISCUSSION,
        "license": LICENSES[SOURCE_TYPE_DISCUSSION],
        "revision": "",
        "content_hash": _hash(body),
        "collected_at": _now(),
    }


def fetch_candidate(candidate: dict, items: dict) -> dict:
    if candidate["source_type"] == SOURCE_TYPE_ORIGINAL:
        return fetch_original(items[candidate["fetch"]["eip_id"]])
    if candidate["source_type"] == SOURCE_TYPE_DEVDOC:
        return fetch_ethorg(candidate)
    return fetch_magicians(candidate)
