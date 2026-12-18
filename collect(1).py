"""DCU AI 부트캠프 공지사항 첫 페이지 수집 -> notices(1).csv

- robots.txt 확인 후 허용될 때만 수집 (없으면(404) 규약상 전체 허용)
- 요청 사이 1초 이상 대기
- 첫 페이지만 수집
- 제목에 '장학', '취업', '마감'이 있으면 표시 (표시 열에 ★, 키워드별 O)
- 중복 방지: 게시글 고유 ID(UUID) 기준, 기존 CSV와 합쳐 이미 있는 글은 다시 추가하지 않음
표준 라이브러리만 사용 (추가 설치 불필요)
"""
import csv
import os
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin

BASE = "https://bootcamp.cu.ac.kr"
LIST_URL = BASE + "/notices"
ROBOTS_URL = BASE + "/robots.txt"
USER_AGENT = "Mozilla/5.0 (compatible; notice-collector/1.0)"
DELAY = 1.0  # 요청 간 대기(초)
KEYWORDS = ["장학", "취업", "마감"]
OUTPUT = "notices(1).csv"
DATE_RE = re.compile(r"^\d{4}[./-]\d{2}[./-]\d{2}$")
ID_RE = re.compile(r"/notices/([0-9a-fA-F-]{36})$")
FIELDS = ["ID", "구분", "분류", "표시", "제목", "날짜", "링크", *KEYWORDS, "키워드"]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def robots_allows(url):
    """robots.txt 확인. 4xx(파일 없음)면 전체 허용, 5xx·접속 실패면 보수적으로 차단."""
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse(fetch(ROBOTS_URL).splitlines())
    except urllib.error.HTTPError as e:
        if 400 <= e.code < 500:
            print(f"robots.txt 없음(HTTP {e.code}) -> 규약상 제한 없음")
            return True
        print(f"robots.txt 확인 실패(HTTP {e.code}) -> 수집 중단")
        return False
    except urllib.error.URLError as e:
        print(f"robots.txt 접속 실패({e.reason}) -> 수집 중단")
        return False
    return rp.can_fetch(USER_AGENT, url)


class BoardParser(HTMLParser):
    """<table> 안의 <tbody> > <tr> 을 파싱한다.
    칸 순서: 번호 | 제목(a > span, 새 글이면 뒤에 'N' 배지 span) | 분류 | 등록일 | 조회
    """

    def __init__(self):
        super().__init__()
        self.in_tbody = False
        self.row = None
        self.cell = None
        self.in_a = False
        self.a_span_depth = 0   # a 안의 몇 번째 span 인지
        self.in_title_span = False
        self.rows = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tbody":
            self.in_tbody = True
        elif not self.in_tbody:
            return
        elif tag == "tr":
            self.row = {"cells": [], "link": "", "title": ""}
        elif tag == "td" and self.row is not None:
            self.cell = []
        elif tag == "a" and self.row is not None:
            href = a.get("href") or ""
            if ID_RE.search(href) and not self.row["link"]:
                self.row["link"] = urljoin(LIST_URL, href)
                self.in_a, self.a_span_depth = True, 0
        elif tag == "span" and self.in_a:
            self.a_span_depth += 1
            # 첫 번째 span 만 제목 ('N' 같은 새 글 배지는 제외)
            self.in_title_span = self.a_span_depth == 1

    def handle_endtag(self, tag):
        if not self.in_tbody:
            return
        if tag == "span" and self.in_title_span:
            self.in_title_span = False
        elif tag == "a" and self.in_a:
            self.in_a = False
            self.row["title"] = " ".join(self.row["title"].split())
        elif tag == "td" and self.cell is not None:
            self.row["cells"].append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row["link"]:
                self.rows.append(self.row)
            self.row = None
        elif tag == "tbody":
            self.in_tbody = False

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        if self.in_title_span:
            self.row["title"] += data


def load_existing(path):
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {r["ID"]: r for r in csv.DictReader(f) if r.get("ID")}


def main():
    # 1) robots.txt 확인
    if not robots_allows(LIST_URL):
        print(f"robots.txt 가 {LIST_URL} 수집을 허용하지 않아 중단합니다.")
        sys.exit(1)
    print("robots.txt 확인: 수집 허용됨")

    time.sleep(DELAY)  # 요청 사이 대기

    # 2) 첫 페이지만 수집
    parser = BoardParser()
    parser.feed(fetch(LIST_URL))

    # 3) 정리 + 페이지 내 중복 제거 (UUID 기준)
    page, dup_in_page = {}, 0
    for r in parser.rows:
        nid = ID_RE.search(r["link"]).group(1)
        if nid in page:
            dup_in_page += 1
            continue
        cells = r["cells"]
        date = next((c for c in cells if DATE_RE.match(c)), "")
        found = [k for k in KEYWORDS if k in r["title"]]
        page[nid] = {
            "ID": nid,
            "구분": "공지" if cells and cells[0] == "공지" else "일반",
            "분류": cells[2] if len(cells) > 2 else "",
            "표시": "★" if found else "",
            "제목": r["title"],
            "날짜": date,
            "링크": r["link"],
            **{k: ("O" if k in found else "") for k in KEYWORDS},
            "키워드": ",".join(found),
        }

    # 4) 기존 CSV 와 합치기 (이미 있는 글은 최신 내용으로 갱신, 새 글만 추가)
    existing = load_existing(OUTPUT)
    new_ids = [nid for nid in page if nid not in existing]
    merged = {**existing, **page}
    notices = sorted(merged.values(),
                     key=lambda n: (n.get("날짜", ""), n["ID"]), reverse=True)

    # 5) CSV 저장 (엑셀에서 한글 깨지지 않도록 utf-8-sig)
    with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(notices)

    # 6) 결과 요약
    print(f"이번 수집: {len(page)}건 (페이지 내 중복 제외 {dup_in_page}건)")
    print(f"새로 추가: {len(new_ids)}건 / 이미 있던 글: {len(page) - len(new_ids)}건")
    print(f"CSV 전체: {len(notices)}건 -> {OUTPUT}")
    print(f"키워드 표시(★): {sum(1 for n in notices if n.get('표시'))}건")
    for k in KEYWORDS:
        hits = [n for n in notices if n.get(k)]
        print(f"  '{k}': {len(hits)}건")
        for n in hits:
            print(f"     ★ [{n['날짜']}] {n['제목']}")


if __name__ == "__main__":
    main()
