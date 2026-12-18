"""이미 본 글(seen_links.txt)을 빼고 새 공지만 골라 alert.md 로 저장

1) seen_links.txt : 이미 알림을 보낸 공지 링크 목록 (한 줄에 하나, 빈 줄/#주석 무시)
2) notices_sample.csv 에서 seen_links 에 없는 공지만 고른다
3) 같은 링크는 한 번만(먼저 나온 행 유지), 날짜는 YYYY-MM-DD 로 통일
4) 새 글 요약을 alert.md 로 저장하고 seen_links.txt 에 새 링크를 추가
   새 글이 0건이면 alert.md 에 '새 공지 없음'
   notices_detail.csv 에 같은 링크의 '한 줄 요약'이 있으면 함께 적는다
표준 라이브러리만 사용
"""
import csv
import os
import re
import sys
from datetime import date, datetime

INPUT = "notices_sample.csv"
SEEN = "seen_links.txt"
ALERT = "alert.md"
DETAIL = "notices_detail.csv"  # 있으면 한 줄 요약을 가져다 쓴다

DATE_PATTERNS = [
    re.compile(r"^(\d{4})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})\.?$"),  # 2026/12/14, 2026. 12. 3.
    re.compile(r"^(\d{4})(\d{2})(\d{2})$"),                              # 20261203
    re.compile(r"^(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일$"),       # 2026년 12월 3일
    re.compile(r"^(\d{2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})\.?$"),  # 26.12.02
]


def normalize_date(text):
    """여러 형식의 날짜를 YYYY-MM-DD 로. 해석할 수 없으면 None."""
    s = (text or "").strip()
    for p in DATE_PATTERNS:
        m = p.match(s)
        if m:
            y, mo, d = (int(g) for g in m.groups())
            if y < 100:
                y += 2000
            try:
                return date(y, mo, d).isoformat()
            except ValueError:
                return None
    return None


def load_seen(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]


def load_summaries(path):
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {r["링크"].strip(): r.get("한 줄 요약", "") for r in csv.DictReader(f)}


def main():
    if not os.path.exists(INPUT):
        sys.exit(f"{INPUT} 이(가) 없습니다.")
    seen_list = load_seen(SEEN)
    seen = set(seen_list)

    with open(INPUT, newline="", encoding="utf-8-sig") as f:
        raw = list(csv.DictReader(f))

    # 3) 같은 링크는 한 번만 + 날짜 YYYY-MM-DD
    unique, dup, bad_date = {}, 0, []
    for r in raw:
        link = (r.get("링크") or "").strip()
        if not link:
            continue
        if link in unique:
            dup += 1
            continue
        d = normalize_date(r.get("날짜"))
        if d is None:
            bad_date.append(r.get("날짜"))
        unique[link] = {"제목": (r.get("제목") or "").strip(),
                        "날짜": d or (r.get("날짜") or "").strip(), "링크": link}

    # 2) seen_links 에 없는 것만
    new = [n for n in unique.values() if n["링크"] not in seen]
    new.sort(key=lambda n: n["날짜"], reverse=True)

    # 4) alert.md
    summaries = load_summaries(DETAIL)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"# 새 공지 알림 ({now})", ""]
    if not new:
        lines.append("새 공지 없음")
    else:
        lines.append(f"새 공지 {len(new)}건")
        lines.append("")
        for n in new:
            lines.append(f"- **{n['날짜']}** [{n['제목']}]({n['링크']})")
            if summaries.get(n["링크"]):
                lines.append(f"  - {summaries[n['링크']]}")
    with open(ALERT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # seen 목록 갱신 (새 링크만 끝에 추가)
    if new:
        with open(SEEN, "a", encoding="utf-8") as f:
            for n in new:
                f.write(n["링크"] + "\n")

    print(f"입력 {len(raw)}행 -> 중복 링크 {dup}개 제거 -> {len(unique)}건")
    print(f"이미 본 글: {len(unique) - len(new)}건 / 새 글: {len(new)}건")
    if bad_date:
        print(f"날짜 해석 실패 {len(bad_date)}건 (원래 값 유지): {bad_date}")
    print(f"저장: {ALERT}" + (f", {SEEN}에 {len(new)}건 추가" if new else " (새 공지 없음)"))


if __name__ == "__main__":
    main()
