"""notices(1).csv -> aireport.html (DCU AI 부트캠프 최근 7일 공지 리포트)

구성(report.py 와 동일): 핵심 숫자 3개 / 요일별 공지 수 선 그래프 / 키워드별 막대 그래프 / 상세 표
차트·표·색은 report.py 의 코드를 그대로 쓰고, 데이터 파일과 출처만 바꾼다.
색을 바꾸려면 report.py 의 COLORS_LIGHT / COLORS_DARK 를 수정한다.
사용법:
    python aireport.py                  # 오늘 기준 최근 7일
    python aireport.py --end 2026-12-18 # 끝 날짜 지정
"""
import report

report.INPUT = "notices(1).csv"
report.OUTPUT = "aireport.html"
report.SOURCE_URL = "https://bootcamp.cu.ac.kr/notices"
report.SOURCE_NAME = "DCU AI 부트캠프 공지사항"
report.REPORT_TITLE = "AI 부트캠프 주간 공지 리포트"
report.COLLECT_SCRIPT = "collect(1).py"

if __name__ == "__main__":
    report.main()
