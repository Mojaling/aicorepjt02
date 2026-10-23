"""EIP·ERC 공식 저장소에서 Final·Review 표준의 메타데이터를 모아 data/eips.json으로 저장한다.

    python data_prep/eips.py                   # 저장소 zip을 새로 받아 수집
    python data_prep/eips.py --zip-dir <폴더>   # 이미 받은 eips.zip·ercs.zip 사용

절차: 저장소 zip → 원문 머리말 파싱 → 필드 정규화 → Moved 제외·번호 중복 제거 → 상태 확인 → eips.json 저장
대량 수집은 GitHub API가 아니라 저장소 zip(요청 2회)으로 한다. 비인증 API는 시간당 60회로 제한된다. (NF2006)
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import tempfile
import time
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "data" / "eips.json"

REPOS = {
    # 이름: (저장소, zip 파일명, 원문 폴더, 공식 페이지 주소 형식)
    "EIPs": ("ethereum/EIPs", "eips.zip", "EIPS", "https://eips.ethereum.org/EIPS/eip-{n}"),
    "ERCs": ("ethereum/ERCs", "ercs.zip", "ERCS", "https://ercs.ethereum.org/ERCS/erc-{n}"),
}
TARGET_STATUS = ("Final", "Review")
LICENSE = "CC0-1.0"

CONTACT = os.getenv("CONTACT_EMAIL", "").strip()
USER_AGENT = f"EIPExplorer/0.1 ({CONTACT}) python-requests" if CONTACT else "EIPExplorer/0.1 python-requests"

FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)

# 서비스용 검색 태그. 제목·설명·Abstract에 대한 키워드 규칙으로 붙이며 사람이 검토하지 않은 값이다.
TOPIC_RULES = {
    "토큰": r"\btokens?\b",
    "NFT": r"\bNFTs?\b|non-fungible|\bERC-?721\b|\bERC-?1155\b",
    "지갑": r"\bwallets?\b",
    "서명": r"\bsignatures?\b|\bsign(ed|ing|er|ers)?\b|\bEIP-?712\b",
    "계정 추상화": r"account abstraction|smart (contract )?accounts?|\bERC-?4337\b|\bEIP-?7702\b",
    "수수료·가스": r"\bgas\b|\bfees?\b",
    "트랜잭션": r"\btransactions?\b",
    "블롭·데이터 가용성": r"\bblobs?\b|data availability",
    "합의·검증자": r"\bconsensus\b|\bvalidators?\b|\bbeacon\b",
    "EVM·옵코드": r"\bEVM\b|\bopcodes?\b|\bprecompiles?\b",
    "인터페이스 감지": r"supportsInterface|interface detection|\bERC-?165\b",
    "메타데이터": r"\bmetadata\b",
    "대여·사용 권한": r"\brental\b|\buser role\b|usage rights",
    "로열티": r"\broyalt(y|ies)\b",
    "소울바운드": r"soulbound|account-bound",
    "금융·볼트": r"\bvaults?\b|\byield\b|\bbonds?\b|\blending\b|\bcollateral\b",
    "크로스체인·L2": r"cross-chain|\bbridges?\b|layer[ -]?2|\bL2s?\b|\brollups?\b",
    "신원·인증": r"\bidentity\b|sign-in|\bauthentication\b|\bDIDs?\b",
}


def download_archives(dest):
    """두 저장소의 기본 브랜치 zip을 받는다. 요청 사이에 1초 쉰다."""
    for i, (repo, zip_name, _, _) in enumerate(REPOS.values()):
        if i:
            time.sleep(1.0)
        url = f"https://codeload.github.com/{repo}/zip/refs/heads/master"
        with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=120, stream=True) as r:
            r.raise_for_status()
            with open(dest / zip_name, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)


def parse_front_matter(text):
    """머리말을 dict로, 나머지를 본문으로 돌려준다. 머리말이 없으면 (None, text)."""
    m = FRONT_MATTER.match(text)
    if not m:
        return None, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip().strip('"')
    return meta, text[m.end():]


def split_authors(value):
    """쉼표로 저자를 나누되 괄호·꺾쇠 안의 쉼표는 나누지 않는다."""
    parts, depth, cur = [], 0, ""
    for ch in value:
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth = max(depth - 1, 0)
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def first_paragraph(body):
    """Abstract(없으면 Simple Summary) 절의 첫 문단과 절 이름을 돌려준다."""
    for section in ("Abstract", "Simple Summary"):
        m = re.search(rf"^##\s+{section}\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S)
        if not m:
            continue
        for para in re.split(r"\n\s*\n", m.group(1)):
            text = " ".join(para.split())
            if text:
                return {"text": text, "section": section}
    return None


def display_prefix(meta):
    return "ERC" if meta.get("category") == "ERC" else "EIP"


def topics_for(meta, abstract):
    text = " ".join(filter(None, [meta.get("title"), meta.get("description"), abstract and abstract["text"]]))
    tags = [tag for tag, pattern in TOPIC_RULES.items() if re.search(pattern, text, re.I)]
    if meta.get("category") == "Networking" and "네트워킹" not in tags:
        tags.append("네트워킹")
    return tags


def load_repo(zip_path, name):
    repo, _, folder, url_fmt = REPOS[name]
    with zipfile.ZipFile(zip_path) as z:
        revision = z.comment.decode("ascii", errors="ignore").strip() or None
        rows = []
        for entry in z.namelist():
            parts = entry.split("/")
            if len(parts) != 3 or parts[1] != folder or not parts[2].endswith(".md"):
                continue
            text = z.read(entry).decode("utf-8", errors="replace")
            meta, body = parse_front_matter(text)
            if not meta or not meta.get("eip"):
                continue
            rows.append({
                "meta": meta,
                "body": body,
                "repository": repo,
                "source_path": f"{folder}/{parts[2]}",
                "url": url_fmt.format(n=meta["eip"]),
                "revision": revision,
            })
    return rows


def build(zip_dir):
    collected_at = {}
    rows = []
    for name, (_, zip_name, _, _) in REPOS.items():
        zip_path = zip_dir / zip_name
        collected_at[name] = dt.datetime.fromtimestamp(zip_path.stat().st_mtime).astimezone().isoformat(timespec="seconds")
        for row in load_repo(zip_path, name):
            row["collected_at"] = collected_at[name]
            rows.append(row)

    # Moved 표시 파일은 다른 저장소의 본문을 가리키므로 제외. 같은 번호는 ERC 저장소를 우선한다.
    by_id = {}
    for row in sorted(rows, key=lambda r: r["repository"] != "ethereum/ERCs"):
        if row["meta"].get("status") == "Moved":
            continue
        by_id.setdefault(row["meta"]["eip"].strip(), row)

    targets = {i: r for i, r in by_id.items() if r["meta"].get("status") in TARGET_STATUS}

    required_by = {i: [] for i in targets}
    for i, row in targets.items():
        for dep in re.findall(r"\d+", row["meta"].get("requires", "")):
            if dep in required_by:
                required_by[dep].append(i)

    items = []
    for i in sorted(targets, key=int):
        row, meta = targets[i], targets[i]["meta"]
        prefix = display_prefix(meta)
        requires_ids = re.findall(r"\d+", meta.get("requires", ""))
        abstract = first_paragraph(row["body"])
        item = {
            "eip_id": i,
            "display_name": f"{prefix}-{i}",
            "aliases": sorted({f"ERC-{i}", f"EIP-{i}", f"ERC{i}", f"EIP{i}"}),
            "title": meta.get("title") or None,
            "description": meta.get("description") or None,
            "abstract": abstract,
            "category": meta.get("category") or None,
            "topics": topics_for(meta, abstract),
            "status": meta.get("status"),
            "type": meta.get("type") or None,
            "created": meta.get("created") or None,
            "authors": split_authors(meta["author"]) if meta.get("author") else [],
            "requires": ",".join(f"EIP-{n}" for n in requires_ids) or None,
            "requires_ids": requires_ids,
            "requires_raw": meta.get("requires") or None,
            "required_by": sorted(required_by[i], key=int),
            "discussions_to": meta.get("discussions-to") or None,
            "url": row["url"],
            "repository": row["repository"],
            "source_path": row["source_path"],
            "collected_at": row["collected_at"],
            "revision": row["revision"],
            "content_hash": "sha256:" + hashlib.sha256(row["body"].encode("utf-8")).hexdigest(),
            "body_chars": len(row["body"]),
            "last_modified": None,
        }
        item["missing_fields"] = [k for k in ("description", "abstract", "category", "requires", "discussions_to")
                                  if item[k] is None]
        items.append(item)

    return {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "sources": [
            {"repository": repo, "revision": next((r["revision"] for r in rows if r["repository"] == repo), None),
             "collected_at": collected_at[name], "license": LICENSE}
            for name, (repo, _, _, _) in REPOS.items()
        ],
        "selection": "status가 Final 또는 Review인 표준. Moved 표시 파일 제외, 번호 중복은 ERC 저장소 우선",
        "field_notes": {
            "requires": "EIP-번호를 쉼표로 이은 정규화 값. 원본은 requires_raw, 번호 목록은 requires_ids",
            "required_by": "이 파일의 표준 중 requires에 이 번호를 쓰는 표준 (수집 후 계산)",
            "abstract": "원문 Abstract 또는 Simple Summary 절의 첫 문단 (원문 그대로)",
            "topics": "제목·설명·Abstract에 대한 키워드 규칙으로 붙인 서비스용 태그. 사람이 검토하지 않음",
            "last_modified": "저장소 zip에서는 파일별 수정 시각을 알 수 없어 비워 둠",
        },
        "count": len(items),
        "items": items,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--zip-dir", type=Path, help="eips.zip·ercs.zip이 있는 폴더 (없으면 새로 받음)")
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    args = parser.parse_args()

    if args.zip_dir:
        data = build(args.zip_dir)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            download_archives(Path(tmp))
            data = build(Path(tmp))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{args.out} 저장: {data['count']}건")


if __name__ == "__main__":
    main()
