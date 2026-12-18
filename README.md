# 학사공지 수집·리포트 (day4)

대구가톨릭대학교 [학사공지(수업/학적)](https://www.cu.ac.kr/plaza/notice/lesson) 게시판을 수집해
CSV로 쌓고, 최근 7일 공지를 한 장짜리 HTML 리포트로 만드는 실습 프로젝트입니다.
Python 표준 라이브러리만 사용하므로 별도 설치가 필요 없습니다.

## 빠른 시작

```bash
python collect.py   # 게시판 첫 페이지 수집 -> notices.csv
python report.py    # 최근 7일 리포트 -> report.html (브라우저로 열기)
```

`report.py --end 2026-12-18`처럼 끝 날짜를 지정할 수 있습니다.

## 구성

| 파일 | 하는 일 |
|---|---|
| `collect.py` | 학사공지 첫 페이지 수집 → `notices.csv`. 게시글 번호(idx)로 중복 제거, 제목의 키워드(장학·취업·마감) 표시 |
| `report.py` | `notices.csv` → `report.html`. 핵심 숫자 3개, 요일별·키워드별 SVG 차트, 상세 표 |
| `collect_detail.py` | 최근 공지 5건의 상세 페이지 수집 → `notices_detail.csv` (제목, 날짜, 링크, 한 줄 요약) |
| `new_notices.py` | `seen_links.txt`에 없는 새 공지만 골라 `alert.md`로 저장하고 seen 목록 갱신 |
| `run_weekly.cmd` | `collect.py` → `report.py`를 순서대로 실행 (Windows 작업 스케줄러용) |
| `collect(1).py`, `aireport.py` | 같은 방식으로 DCU AI 부트캠프 공지를 수집·리포트 (`notices(1).csv`, `aireport.html`) |
| `미니페이지/` | 분류 필터가 있는 공지 카드 연습 페이지 (`index.html`, `style.css`, `app.js`) |

결과물 예시: `report.html`, `notices.csv`, `notices_detail.csv`, `alert.md`, `weekly_notice.md`,
게시판 1·2페이지 캡처(`notice_page1.png`, `notice_page2.png`), 주간 리포트 PDF.

## 리포트 기능

- **검색·필터**: 상세 표 위의 검색창(대소문자 구분 없음)과 [전체]/[장학]/[취업]/[마감] 버튼. 둘을 함께 적용하고 표시 건수를 보여 줍니다.
- **인쇄/PDF**: `Ctrl + P` 시 A4 세로에 맞추고 검색창·버튼은 숨깁니다. 차트·요약·표 행이 페이지 중간에서 잘리지 않고, 색도 그대로 인쇄됩니다.
- **다크 모드** 자동 대응. 색은 `report.py`의 `COLORS_LIGHT` / `COLORS_DARK`에서 바꿉니다.
- `report.html`은 생성 결과물입니다. 수정은 `report.py`에서 하세요 (다음 실행 때 덮어써짐).

## 수집 규칙과 실패 처리 (`collect.py`)

- `robots.txt`가 허용할 때만 수집하고, 요청 사이 1초 이상 쉽니다.
- 다음 경우를 실패로 처리하고 종료 코드 1로 끝냅니다. 이때 `run_weekly.cmd`는 `report.py`를 건너뜁니다.
  1. 사이트 접속 실패 (HTTP 오류, 타임아웃 등)
  2. 수집 결과 0건
  3. CSV 저장 실패 (임시 파일에 쓴 뒤 교체하므로 기존 `notices.csv`는 보존)
- 실행할 때마다 `run_log.txt`에 `시각 | 성공/실패 | 요약`을 한 줄씩 남깁니다.
- 실패하면 웹훅으로 알립니다. 주소는 `.env`에 넣습니다 (Discord·Slack 지원).

  ```
  WEBHOOK_URL=https://discord.com/api/webhooks/...
  ```

  알림 본문에는 단계·오류 종류·시각만 들어가고, URL과 파일 경로는 지워집니다.
  `.env`는 `.gitignore`에 들어 있어 커밋되지 않습니다.

## 매주 자동 실행 (Windows)

매주 월요일 09:00에 실행하도록 작업 스케줄러에 등록하는 예입니다 (PowerShell).

```powershell
$dir = "<day4 폴더 경로>"
$action   = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$dir\run_weekly.cmd`"" -WorkingDirectory $dir
$trigger  = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 9am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "CU-Weekly-Notice" -Action $action -Trigger $trigger -Settings $settings
```

- `run_weekly.cmd` 안의 Python 경로(`PY=`)를 자기 PC에 맞게 고치세요.
- 노트북은 기본값이 '배터리 사용 시 시작 안 함'이라 `-AllowStartIfOnBatteries`가 필요합니다.
- 실행 결과는 `run.log`에 쌓입니다.

## 참고

- 수집 데이터의 저작권은 각 게시판 운영 기관에 있습니다. 학습 목적으로만 사용하세요.
- 게시판 고정 공지는 모든 페이지에 반복되므로, 여러 페이지를 모을 때는 중복 제거가 필요합니다.
