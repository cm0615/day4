"""대구가톨릭대학교 학사공지(수업/학적) 첫 페이지 수집 -> notices.csv

- robots.txt 확인 후 허용될 때만 수집
- 요청 사이 1초 이상 대기
- 첫 페이지만 수집
- 제목에 '장학', '취업', '마감'이 있으면 표시 (표시 열에 ★, 키워드별 O)
- 중복 방지: 게시글 고유번호(idx) 기준
    * 같은 페이지 안의 중복 제거
    * 기존 notices.csv 가 있으면 합쳐서, 이미 있던 글은 다시 추가하지 않음
표준 라이브러리만 사용 (추가 설치 불필요)
"""
import base64
import csv
import os
import re
import sys
import time
import urllib.request
import urllib.robotparser
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin

BASE = "https://www.cu.ac.kr"
LIST_URL = BASE + "/plaza/notice/lesson"
ROBOTS_URL = BASE + "/robots.txt"
USER_AGENT = "Mozilla/5.0 (compatible; notice-collector/1.0)"
DELAY = 1.0  # 요청 간 대기(초)
KEYWORDS = ["장학", "취업", "마감"]
OUTPUT = "notices.csv"
DATE_RE = re.compile(r"^\d{4}[/.-]\d{2}[/.-]\d{2}$")
FIELDS = ["ID", "구분", "표시", "제목", "날짜", "링크", *KEYWORDS, "키워드"]


def notice_id(link):
    """링크의 mv_data(base64)에서 게시글 고유번호 idx 를 꺼낸다.

    링크에는 startPage, listNo 도 들어 있어서 같은 글이라도 페이지마다
    링크 문자열이 달라질 수 있다. 그래서 링크 대신 idx 로 중복을 판단한다.
    """
    m = re.search(r"mv_data=([^&]+)", link)
    if m:
        data = m.group(1).rstrip("|")
        try:
            decoded = base64.b64decode(data + "=" * (-len(data) % 4)).decode()
            idx = re.search(r"(?:^|&)idx=(\d+)", decoded)
            if idx:
                return idx.group(1)
        except ValueError:
            pass
    return link  # idx 를 못 찾으면 링크 자체를 키로 사용


def load_existing(path):
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return {(r.get("ID") or notice_id(r.get("링크", ""))): r for r in rows}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


class BoardParser(HTMLParser):
    """div.board_list 안의 tbody > tr 들을 파싱한다."""

    def __init__(self):
        super().__init__()
        self.in_board = False
        self.board_depth = 0
        self.in_tbody = False
        self.row = None       # {'cells': [...], 'link': str}
        self.cell = None      # 현재 td 텍스트 조각
        self.in_title_a = False
        self.title_parts = []
        self.rows = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            if self.in_board:
                self.board_depth += 1
            elif "board_list" in (a.get("class") or "").split():
                self.in_board, self.board_depth = True, 1
            return
        if not self.in_board:
            return
        if tag == "tbody":
            self.in_tbody = True
        elif tag == "tr" and self.in_tbody:
            self.row = {"cells": [], "link": "", "title": ""}
        elif tag == "td" and self.row is not None:
            self.cell = []
        elif tag == "a" and self.row is not None:
            href = a.get("href") or ""
            if "mode=view" in href and not self.row["link"]:
                self.row["link"] = urljoin(LIST_URL, unescape(href))
                self.in_title_a = True
                self.title_parts = []

    def handle_endtag(self, tag):
        if tag == "div" and self.in_board:
            self.board_depth -= 1
            if self.board_depth == 0:
                self.in_board = False
            return
        if not self.in_board:
            return
        if tag == "a" and self.in_title_a:
            self.in_title_a = False
            self.row["title"] = " ".join("".join(self.title_parts).split())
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
        if self.in_title_a:
            self.title_parts.append(data)


def main():
    # 1) robots.txt 확인
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(fetch(ROBOTS_URL).splitlines())
    if not rp.can_fetch(USER_AGENT, LIST_URL):
        print(f"robots.txt 가 {LIST_URL} 수집을 허용하지 않아 중단합니다.")
        sys.exit(1)
    print("robots.txt 확인: 수집 허용됨")

    time.sleep(DELAY)  # 요청 사이 대기

    # 2) 첫 페이지만 수집
    parser = BoardParser()
    parser.feed(fetch(LIST_URL))

    # 3) 이번 페이지 정리 + 페이지 내 중복 제거 (idx 기준)
    page, dup_in_page = {}, 0
    for r in parser.rows:
        nid = notice_id(r["link"])
        if nid in page:
            dup_in_page += 1
            continue
        date = next((c for c in r["cells"] if DATE_RE.match(c)), "")
        first = r["cells"][0] if r["cells"] else ""
        found = [k for k in KEYWORDS if k in r["title"]]
        page[nid] = {
            "ID": nid,
            "구분": "공지" if "공지" in first else "일반",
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
