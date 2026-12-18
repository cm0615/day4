"""notices.csv -> report.html (최근 7일 공지 리포트)

구성: 핵심 숫자 3개 / 요일별 공지 수 선 그래프 / 키워드별 막대 그래프 / 상세 표
- 외부 라이브러리·CDN 없이 HTML 한 파일 (브라우저로 바로 열기)
- 핵심 숫자와 표는 같은 목록(rows)에서 계산하므로 건수가 항상 일치
사용법:
    python report.py                  # 오늘 기준 최근 7일
    python report.py --end 2026-12-18 # 끝 날짜 지정
"""
import argparse
import csv
import sys
from datetime import date, datetime, timedelta
from html import escape

INPUT = "notices.csv"
OUTPUT = "report.html"
SOURCE_URL = "https://www.cu.ac.kr/plaza/notice/lesson"
SOURCE_NAME = "대구가톨릭대학교 학사공지(수업/학적)"
KEYWORDS = ["장학", "취업", "마감"]
DAYS = 7
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]

# ── 색 (CLAUDE.md에 색 규칙이 없어 기본 팔레트 사용. 바꿀 땐 여기만 수정) ──
COLORS_LIGHT = {
    "surface": "#ffffff", "page": "#f6f7f9", "text": "#191919",
    "text2": "#666666", "grid": "#e6e6e6", "border": "#dddddd",
    "series": "#257de0", "accent_bg": "#eaf3fd",
}
COLORS_DARK = {
    "surface": "#191919", "page": "#111111", "text": "#efefef",
    "text2": "#9c9c9c", "grid": "#333333", "border": "#333333",
    "series": "#338ced", "accent_bg": "#1c2a3a",
}


def parse_date(s):
    try:
        return datetime.strptime(s.strip().replace(".", "/").replace("-", "/"),
                                 "%Y/%m/%d").date()
    except ValueError:
        return None


def load_rows(start, end):
    with open(INPUT, newline="", encoding="utf-8-sig") as f:
        all_rows = list(csv.DictReader(f))
    rows = []
    for r in all_rows:
        d = parse_date(r.get("날짜", ""))
        if d and start <= d <= end:
            r["_date"] = d
            r["_kw"] = [k for k in KEYWORDS if k in r.get("제목", "")]
            rows.append(r)
    rows.sort(key=lambda r: (r["_date"], r.get("ID", "")), reverse=True)
    return rows, len(all_rows)


def css_vars(c):
    return "".join(f"--{k}:{v};" for k, v in c.items())


# ── 차트 (SVG 직접 생성) ──────────────────────────────────────────
W, H = 560, 260
PAD_L, PAD_R, PAD_T, PAD_B = 40, 16, 24, 52
INSET = 24  # 선 그래프 양 끝 점을 축에서 띄우는 여백


def nice_max(v):
    return max(2, v + (v % 2))  # 최소 2, 짝수로 올림 → 눈금 0, 절반, 최대


def y_axis(ymax, inner_h):
    out = []
    for i in range(3):
        val = ymax * i / 2
        y = PAD_T + inner_h - inner_h * i / 2
        out.append(f'<line x1="{PAD_L}" x2="{W - PAD_R}" y1="{y:.1f}" y2="{y:.1f}" '
                   f'class="grid"/>')
        out.append(f'<text x="{PAD_L - 8}" y="{y + 4:.1f}" class="tick" '
                   f'text-anchor="end">{val:g}</text>')
    return out


def line_chart(days, counts):
    inner_w, inner_h = W - PAD_L - PAD_R, H - PAD_T - PAD_B
    ymax = nice_max(max(counts))
    step = (inner_w - 2 * INSET) / (len(days) - 1)
    pts = [(PAD_L + INSET + i * step, PAD_T + inner_h - inner_h * c / ymax)
           for i, c in enumerate(counts)]
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="요일별 공지 수 선 그래프">']
    out += y_axis(ymax, inner_h)
    out.append('<polyline class="line" points="'
               + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '"/>')
    for (x, y), d, c in zip(pts, days, counts):
        label = f"{d:%m/%d}({WEEKDAYS[d.weekday()]})"
        tip = f"{label} · {c}건"
        out.append(f'<g class="pt" data-tip="{escape(tip)}">'
                   f'<rect x="{x - step / 2:.1f}" y="{PAD_T}" width="{step:.1f}" '
                   f'height="{inner_h}" class="hit"/>'
                   f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{PAD_T}" '
                   f'y2="{PAD_T + inner_h}" class="cross"/>'
                   f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" class="dot"/></g>')
        if c:
            out.append(f'<text x="{x:.1f}" y="{y - 12:.1f}" class="val" '
                       f'text-anchor="middle">{c}</text>')
        out.append(f'<text x="{x:.1f}" y="{H - PAD_B + 24}" class="tick" '
                   f'text-anchor="middle">{WEEKDAYS[d.weekday()]}</text>')
        out.append(f'<text x="{x:.1f}" y="{H - PAD_B + 40}" class="tick sub" '
                   f'text-anchor="middle">{d:%m/%d}</text>')
    out.append("</svg>")
    return "".join(out)


def bar_chart(labels, counts):
    inner_w, inner_h = W - PAD_L - PAD_R, H - PAD_T - PAD_B
    ymax = nice_max(max(counts))
    slot = inner_w / len(labels)
    bw = min(64, slot * 0.5)
    base = PAD_T + inner_h
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="키워드별 공지 수 막대 그래프">']
    out += y_axis(ymax, inner_h)
    for i, (lab, c) in enumerate(zip(labels, counts)):
        cx = PAD_L + slot * (i + 0.5)
        h = inner_h * c / ymax
        x = cx - bw / 2
        r = min(4, h)  # 위쪽만 둥글게, 아래는 기준선에 붙임
        if h > 0:
            path = (f"M{x:.1f},{base} V{base - h + r:.1f} "
                    f"Q{x:.1f},{base - h:.1f} {x + r:.1f},{base - h:.1f} "
                    f"H{x + bw - r:.1f} Q{x + bw:.1f},{base - h:.1f} "
                    f"{x + bw:.1f},{base - h + r:.1f} V{base} Z")
            mark = f'<path d="{path}" class="bar"/>'
        else:
            mark = (f'<line x1="{x:.1f}" x2="{x + bw:.1f}" y1="{base}" '
                    f'y2="{base}" class="bar-zero"/>')
        out.append(f'<g class="pt" data-tip="{escape(lab)} · {c}건">'
                   f'<rect x="{cx - slot / 2:.1f}" y="{PAD_T}" width="{slot:.1f}" '
                   f'height="{inner_h}" class="hit"/>{mark}</g>')
        out.append(f'<text x="{cx:.1f}" y="{base - h - 8:.1f}" class="val" '
                   f'text-anchor="middle">{c}건</text>')
        out.append(f'<text x="{cx:.1f}" y="{H - PAD_B + 20}" class="tick" '
                   f'text-anchor="middle">{escape(lab)}</text>')
    out.append("</svg>")
    return "".join(out)


# ── HTML ─────────────────────────────────────────────────────────
def build_html(rows, total_csv, start, end):
    days = [start + timedelta(i) for i in range((end - start).days + 1)]
    day_counts = [sum(1 for r in rows if r["_date"] == d) for d in days]
    kw_counts = [sum(1 for r in rows if k in r["_kw"]) for k in KEYWORDS]

    # 핵심 숫자 3개 — 모두 아래 표(rows)에서 계산
    n_total = len(rows)
    n_kw = sum(1 for r in rows if r["_kw"])
    n_pinned = sum(1 for r in rows if r.get("구분") == "공지")

    period = (f"{start:%Y.%m.%d}({WEEKDAYS[start.weekday()]}) ~ "
              f"{end:%Y.%m.%d}({WEEKDAYS[end.weekday()]})")

    if rows:
        body = []
        for i, r in enumerate(rows, 1):
            kw = " ".join(f'<span class="tag">{escape(k)}</span>' for k in r["_kw"])
            star = '<span class="star" aria-label="키워드 포함">★</span> ' if r["_kw"] else ""
            body.append(
                f'<tr><td class="num">{i}</td>'
                f'<td>{r["_date"]:%m/%d}({WEEKDAYS[r["_date"].weekday()]})</td>'
                f'<td>{escape(r.get("구분", ""))}</td>'
                f'<td>{star}<a href="{escape(r.get("링크", ""))}" target="_blank" '
                f'rel="noopener">{escape(r.get("제목", ""))}</a></td>'
                f'<td>{kw or "-"}</td></tr>')
        table_body = "".join(body)
    else:
        table_body = '<tr><td colspan="5" class="empty">이 기간에 올라온 공지가 없습니다.</td></tr>'

    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>학사공지 주간 리포트 · {start:%m/%d}~{end:%m/%d}</title>
<style>
  :root {{ color-scheme: light; {css_vars(COLORS_LIGHT)} }}
  @media (prefers-color-scheme: dark) {{
    :root {{ color-scheme: dark; {css_vars(COLORS_DARK)} }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--page); color: var(--text);
         font-family: "Pretendard", "Malgun Gothic", "Apple SD Gothic Neo", sans-serif;
         line-height: 1.5; }}
  main {{ max-width: 1180px; margin: 0 auto; padding: 32px 20px 24px; }}
  header h1 {{ margin: 0 0 4px; font-size: 24px; }}
  header p {{ margin: 0; color: var(--text2); font-size: 14px; }}
  .card {{ background: var(--surface); border: 1px solid var(--border);
          border-radius: 12px; padding: 20px; }}
  .stats {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px;
           margin: 24px 0 16px; }}
  .stat .label {{ color: var(--text2); font-size: 14px; }}
  .stat .value {{ font-size: 40px; font-weight: 700; line-height: 1.2; margin-top: 4px;
                 font-variant-numeric: tabular-nums; }}
  .stat .value small {{ font-size: 18px; font-weight: 500; margin-left: 2px; }}
  .stat .hint {{ color: var(--text2); font-size: 13px; margin-top: 4px; }}
  .charts {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }}
  h2 {{ font-size: 16px; margin: 0 0 4px; }}
  .card > .desc {{ color: var(--text2); font-size: 13px; margin: 0 0 8px; }}
  svg {{ width: 100%; height: auto; display: block; overflow: visible; }}
  .grid {{ stroke: var(--grid); stroke-width: 1; }}
  .tick {{ fill: var(--text2); font-size: 12px; }}
  .tick.sub {{ font-size: 11px; }}
  .val {{ fill: var(--text); font-size: 12px; font-weight: 600; }}
  .line {{ fill: none; stroke: var(--series); stroke-width: 2;
          stroke-linejoin: round; stroke-linecap: round; }}
  .dot {{ fill: var(--series); stroke: var(--surface); stroke-width: 2; }}
  .bar {{ fill: var(--series); }}
  .bar-zero {{ stroke: var(--text2); stroke-width: 2; stroke-dasharray: 3 3; }}
  .hit {{ fill: transparent; }}
  .cross {{ stroke: var(--text2); stroke-width: 1; stroke-dasharray: 2 3; opacity: 0; }}
  .pt:hover .cross {{ opacity: 1; }}
  .pt:hover .dot {{ r: 7; }}
  .pt:hover .bar {{ opacity: .85; }}
  #tip {{ position: fixed; pointer-events: none; background: var(--text);
         color: var(--surface); font-size: 13px; padding: 6px 10px; border-radius: 6px;
         opacity: 0; transition: opacity .1s; white-space: nowrap; z-index: 10; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  caption {{ text-align: left; color: var(--text2); font-size: 13px; padding-bottom: 8px; }}
  th, td {{ padding: 10px 8px; border-bottom: 1px solid var(--grid); text-align: left;
           vertical-align: top; }}
  th {{ color: var(--text2); font-weight: 600; font-size: 13px; }}
  td.num {{ color: var(--text2); font-variant-numeric: tabular-nums; width: 40px; }}
  td a {{ color: var(--text); text-decoration: none; }}
  td a:hover {{ color: var(--series); text-decoration: underline; }}
  .tag {{ display: inline-block; background: var(--accent_bg); color: var(--text);
         border-radius: 999px; padding: 1px 8px; font-size: 12px; margin-right: 4px; }}
  .star {{ color: var(--series); }}
  .empty {{ text-align: center; color: var(--text2); padding: 32px; }}
  tfoot td {{ font-weight: 600; border-bottom: none; }}
  footer {{ color: var(--text2); font-size: 13px; margin-top: 24px;
           border-top: 1px solid var(--border); padding-top: 12px; }}
  footer a {{ color: var(--text2); }}
  @media (max-width: 760px) {{
    .stats, .charts {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
<main>
  <header>
    <h1>학사공지 주간 리포트</h1>
    <p>{period} · 최근 {DAYS}일 · {escape(SOURCE_NAME)}</p>
  </header>

  <section class="stats" aria-label="핵심 숫자">
    <div class="card stat">
      <div class="label">최근 {DAYS}일 공지</div>
      <div class="value" id="stat-total">{n_total}<small>건</small></div>
      <div class="hint">아래 표의 전체 건수</div>
    </div>
    <div class="card stat">
      <div class="label">키워드 포함 (★)</div>
      <div class="value" id="stat-kw">{n_kw}<small>건</small></div>
      <div class="hint">제목에 {"·".join(KEYWORDS)} 중 하나 이상</div>
    </div>
    <div class="card stat">
      <div class="label">고정 공지</div>
      <div class="value" id="stat-pinned">{n_pinned}<small>건</small></div>
      <div class="hint">게시판 상단 고정 글</div>
    </div>
  </section>

  <section class="charts">
    <div class="card">
      <h2>요일별 공지 수</h2>
      <p class="desc">날짜별 등록 건수</p>
      {line_chart(days, day_counts)}
    </div>
    <div class="card">
      <h2>키워드별 공지 수</h2>
      <p class="desc">한 글에 키워드가 여러 개면 각각 셈</p>
      {bar_chart(KEYWORDS, kw_counts)}
    </div>
  </section>

  <section class="card">
    <h2>상세 목록</h2>
    <table>
      <caption>{period} 등록 공지 (최신순) · 제목을 누르면 원문으로 이동</caption>
      <thead><tr><th>#</th><th>날짜</th><th>구분</th><th>제목</th><th>키워드</th></tr></thead>
      <tbody>{table_body}</tbody>
      <tfoot><tr><td colspan="5">합계 <span id="table-total">{n_total}</span>건</td></tr></tfoot>
    </table>
  </section>

  <footer>
    생성 시각: {generated} ·
    출처: <a href="{SOURCE_URL}" target="_blank" rel="noopener">{escape(SOURCE_NAME)}</a>
    ({SOURCE_URL}) · 데이터 파일: {INPUT} (전체 {total_csv}건 중 기간 내 {n_total}건)
  </footer>
</main>
<div id="tip" role="tooltip"></div>
<script>
  const tip = document.getElementById('tip');
  document.querySelectorAll('.pt').forEach(g => {{
    g.addEventListener('mousemove', e => {{
      tip.textContent = g.dataset.tip;
      tip.style.left = (e.clientX + 12) + 'px';
      tip.style.top = (e.clientY - 32) + 'px';
      tip.style.opacity = 1;
    }});
    g.addEventListener('mouseleave', () => tip.style.opacity = 0);
  }});
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="notices.csv 로 최근 7일 공지 리포트 생성")
    ap.add_argument("--end", help="끝 날짜 YYYY-MM-DD (기본: 오늘)")
    args = ap.parse_args()
    end = datetime.strptime(args.end, "%Y-%m-%d").date() if args.end else date.today()
    start = end - timedelta(DAYS - 1)

    try:
        rows, total_csv = load_rows(start, end)
    except FileNotFoundError:
        sys.exit(f"{INPUT} 가 없습니다. 먼저 python collect.py 를 실행하세요.")

    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(build_html(rows, total_csv, start, end))

    n_kw = sum(1 for r in rows if r["_kw"])
    n_pinned = sum(1 for r in rows if r.get("구분") == "공지")
    print(f"기간: {start} ~ {end}")
    print(f"핵심 숫자: 공지 {len(rows)}건 / 키워드 포함 {n_kw}건 / 고정 공지 {n_pinned}건")
    print(f"표 행 수: {len(rows)}건")
    print(f"저장: {OUTPUT}")


if __name__ == "__main__":
    main()
