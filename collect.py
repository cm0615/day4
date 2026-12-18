"""대구가톨릭대학교 학사공지(수업/학적) 첫 페이지 수집 -> notices.csv

- robots.txt 확인 후 허용될 때만 수집
- 요청 사이 1초 이상 대기
- 첫 페이지만 수집
- 제목에 '장학', '취업', '마감'이 있으면 표시 (표시 열에 ★, 키워드별 O)
- 중복 방지: 게시글 고유번호(idx) 기준
    * 같은 페이지 안의 중복 제거
    * 기존 notices.csv 가 있으면 합쳐서, 이미 있던 글은 다시 추가하지 않음
- 실패 감지: ① 사이트 접속 실패 ② 수집 결과 0건 ③ CSV 저장 실패
    * 실행 기록(성공/실패, 시각, 오류 요약)을 run_log.txt 에 한 줄씩 남김
    * 실패하면 웹훅으로 알림 (주소는 .env 의 WEBHOOK_URL, 환경변수가 있으면 우선)
    * 알림 본문에는 단계와 오류 종류만 넣고 URL·파일 경로는 지움
    * 실패 시 종료 코드 1 (run_weekly.cmd 가 report.py 를 건너뜀)
표준 라이브러리만 사용 (추가 설치 불필요)
"""
import base64
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import datetime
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
RUN_LOG = "run_log.txt"
ENV_FILE = ".env"
JOB_NAME = "학사공지 수집(collect.py)"


class StepError(Exception):
    """어느 단계에서 실패했는지 담는 예외. summary 는 알림·로그에 쓰는 짧은 설명."""

    def __init__(self, step, summary):
        super().__init__(summary)
        self.step, self.summary = step, summary


# ── 실행 기록 / 웹훅 알림 ────────────────────────────────────────────
def load_env(path=ENV_FILE):
    """KEY=VALUE 형식의 .env 를 읽는다 (따옴표·주석 허용). 없으면 빈 dict."""
    env = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def scrub(text):
    """알림·로그에 URL, 파일 경로가 새지 않도록 지운다."""
    text = re.sub(r"https?://\S+", "<URL>", str(text))
    text = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*", "<경로>", text)
    return " ".join(text.split())[:300]


def error_summary(e):
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code} {e.reason}"
    if isinstance(e, urllib.error.URLError):
        return f"접속 오류: {type(e.reason).__name__} {e.reason}"
    if isinstance(e, OSError) and e.strerror:
        return f"{type(e).__name__}: {e.strerror}"  # filename 은 넣지 않음
    return f"{type(e).__name__}: {e}"


def write_log(status, detail):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(RUN_LOG, "a", encoding="utf-8") as f:
            f.write(f"{now} | {status} | {scrub(detail)}\n")
    except OSError as e:
        print(f"run_log.txt 기록 실패: {error_summary(e)}", file=sys.stderr)


def send_webhook(step, summary):
    """실패 알림을 보낸다. 결과 문자열을 돌려준다 (주소는 절대 출력하지 않음)."""
    url = os.environ.get("WEBHOOK_URL") or load_env().get("WEBHOOK_URL", "")
    if not url:
        return "알림 안 보냄(WEBHOOK_URL 없음)"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg = (f"[수집 실패] {JOB_NAME}\n"
           f"- 단계: {step}\n- 오류: {scrub(summary)}\n- 시각: {now}")
    # Discord 는 content, Slack 은 text 를 읽는다. 둘 다 넣어 어느 쪽이든 동작
    if "hooks.slack.com" in url:
        payload = {"text": msg}
    elif "discord" in url:
        payload = {"content": msg}
    else:
        payload = {"text": msg, "content": msg}
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return f"알림 전송됨(HTTP {resp.status})"
    except Exception as e:  # 알림 실패가 원래 오류를 가리지 않도록
        return f"알림 전송 실패({scrub(error_summary(e))})"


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


def fetch_step(url):
    """fetch + 실패를 '① 사이트 접속' 단계 오류로 바꿔 준다."""
    try:
        return fetch(url)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise StepError("① 사이트 접속", error_summary(e)) from e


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


def collect():
    """수집 본체. 실패하면 StepError 를 던지고, 성공하면 로그용 요약을 돌려준다."""
    # 1) robots.txt 확인
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(fetch_step(ROBOTS_URL).splitlines())
    if not rp.can_fetch(USER_AGENT, LIST_URL):
        raise StepError("① 사이트 접속", "robots.txt 가 수집을 허용하지 않음")
    print("robots.txt 확인: 수집 허용됨")

    time.sleep(DELAY)  # 요청 사이 대기

    # 2) 첫 페이지만 수집
    parser = BoardParser()
    parser.feed(fetch_step(LIST_URL))
    if not parser.rows:
        raise StepError("② 수집 결과", "공지 목록이 0건 (주소나 페이지 구조가 바뀌었을 수 있음)")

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
    #    임시 파일에 먼저 쓰고 바꿔치기 → 저장 중 실패해도 기존 notices.csv 는 그대로
    tmp = OUTPUT + ".tmp"
    try:
        with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            w.writeheader()
            w.writerows(notices)
        os.replace(tmp, OUTPUT)
    except OSError as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise StepError("③ CSV 저장", error_summary(e)) from e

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

    return f"수집 {len(page)}건, 새 글 {len(new_ids)}건, CSV 전체 {len(notices)}건"


def main():
    try:
        summary = collect()
    except StepError as e:
        notify = send_webhook(e.step, e.summary)
        write_log("실패", f"단계: {e.step} | 오류: {e.summary} | {notify}")
        print(f"[실패] {e.step}: {e.summary} ({notify})", file=sys.stderr)
        sys.exit(1)
    except Exception as e:  # 예상 못 한 오류도 기록·알림
        summary = error_summary(e)
        notify = send_webhook("기타", summary)
        write_log("실패", f"단계: 기타 | 오류: {summary} | {notify}")
        raise
    write_log("성공", summary)


if __name__ == "__main__":
    main()
