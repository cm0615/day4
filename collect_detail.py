"""학사공지 목록에서 최근 공지 5건을 골라 상세 페이지를 수집 -> notices_detail.csv

- robots.txt 확인 후 허용될 때만 수집
- 요청 사이 1초 이상 대기, 처음에는 5건만
- 상세 페이지 구조:
    div.board_view
      ├ div.view_info     제목(h6), 작성일/작성자/조회수(span)
      ├ div.view_content  본문 (에디터 HTML: 텍스트, 표, <img>)
      └ ul.attach         첨부파일 링크 (/bbs/nfupload_down.php?...)
- 저장 열: 제목, 날짜, 링크, 한 줄 요약
  * 한 줄 요약은 본문 텍스트 앞부분으로 채운다.
    본문이 이미지/첨부뿐이면 그 사실과 이미지·첨부 개수를 적는다.
표준 라이브러리만 사용
"""
import csv
import sys
import time
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin

from collect import (BASE, DATE_RE, DELAY, LIST_URL, ROBOTS_URL, USER_AGENT,
                     BoardParser, fetch, notice_id)

LIMIT = 5
OUTPUT = "notices_detail.csv"
FIELDS = ["제목", "날짜", "링크", "한 줄 요약"]
SUMMARY_LEN = 80


class DetailParser(HTMLParser):
    """view_info 의 h6 제목, view_content 의 텍스트·이미지, ul.attach 의 첨부파일을 모은다."""

    def __init__(self):
        super().__init__()
        self.depth = 0          # view_content 안에서의 div 깊이
        self.in_attach = False
        self.in_attach_a = False
        self.skip = 0           # script/style 안
        self.in_info = self.in_h6 = False
        self.title = ""
        self.text, self.images, self.attachments = [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "div" and "view_info" in classes:
            self.in_info = True
        elif tag == "h6" and self.in_info:
            self.in_h6 = True
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "view_content" in classes:
                self.depth = 1
        elif tag == "ul" and "attach" in classes:
            self.in_attach = True
        elif tag == "img" and self.depth and a.get("src"):
            self.images.append(urljoin(BASE, a["src"]))
        elif tag == "a" and self.in_attach:
            self.in_attach_a = True
            self.attachments.append({"name": "", "url": urljoin(BASE, a.get("href", ""))})
        elif tag in ("p", "br", "li", "tr") and self.depth:
            self.text.append(" ")

    def handle_endtag(self, tag):
        if tag == "h6" and self.in_h6:
            self.in_h6 = self.in_info = False
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        elif tag == "div" and self.depth:
            self.depth -= 1
        elif tag == "ul" and self.in_attach:
            self.in_attach = False
        elif tag == "a" and self.in_attach_a:
            self.in_attach_a = False

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_h6:
            self.title += data
        elif self.in_attach_a:
            self.attachments[-1]["name"] += data.strip()
        elif self.depth:
            self.text.append(data)

    @property
    def body(self):
        return " ".join("".join(self.text).split())


def auto_summary(d):
    if d.body:
        s = d.body
        return s if len(s) <= SUMMARY_LEN else s[:SUMMARY_LEN] + "…"
    return f"(본문 텍스트 없음: 이미지 {len(d.images)}개, 첨부 {len(d.attachments)}개)"


def main():
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(fetch(ROBOTS_URL).splitlines())
    if not rp.can_fetch(USER_AGENT, LIST_URL):
        sys.exit(f"robots.txt 가 {LIST_URL} 수집을 허용하지 않아 중단합니다.")
    print("robots.txt 확인: 수집 허용됨")

    time.sleep(DELAY)
    board = BoardParser()
    board.feed(fetch(LIST_URL))

    # 고정 공지와 일반 글을 합쳐 날짜(최신순) 기준으로 5건, 같은 글은 한 번만
    seen, items = set(), []
    for r in board.rows:
        nid = notice_id(r["link"])
        if nid in seen:
            continue
        seen.add(nid)
        date = next((c for c in r["cells"] if DATE_RE.match(c)), "")
        items.append({"id": nid, "title": r["title"], "date": date, "link": r["link"]})
    items.sort(key=lambda x: (x["date"], int(x["id"]) if x["id"].isdigit() else 0), reverse=True)
    items = items[:LIMIT]

    rows = []
    for i, it in enumerate(items, 1):
        time.sleep(DELAY)  # 요청 사이 1초 이상
        d = DetailParser()
        d.feed(fetch(it["link"]))
        print(f"\n[{i}] {it['date']} {it['title']}")
        print(f"    본문 텍스트: {d.body[:100] or '(없음)'}")
        for src in d.images:
            print(f"    본문 이미지: {src}")
        for att in d.attachments:
            print(f"    첨부: {att['name']}")
        rows.append({"제목": " ".join(d.title.split()) or it["title"], "날짜": it["date"], "링크": it["link"],
                     "한 줄 요약": auto_summary(d)})

    with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"\n저장: {OUTPUT} ({len(rows)}건)")


if __name__ == "__main__":
    main()
