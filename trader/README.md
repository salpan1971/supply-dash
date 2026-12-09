# 모의투자 → 실제 주문 브리지 (한국투자증권 KIS Open API)

대시보드 **모의투자 탭의 '진입' · '진입대기' 종목**을 증권사 계좌 주문으로 옮기는 PC용 프로그램입니다.
키·계좌는 내 PC의 `.env`에만 두며, 웹사이트/저장소에는 올라가지 않습니다.

## 준비
1. KIS Developers에서 앱키/시크릿 발급(모의투자 신청 포함) → `cp .env.example .env` 후 입력
2. `pip install requests`
3. 모의투자 탭 하단 **내보내기** 버튼 → `supply-sim-backup.json` 저장 (또는 `--state https://…/api/state`)

## 사용
```bash
cd trader
python bridge.py status --state ~/Downloads/supply-sim-backup.json            # 진입/진입대기 현황
python bridge.py run    --state ~/Downloads/supply-sim-backup.json            # dry-run (주문 안 보냄)
python bridge.py run    --state ... --mode paper --send                       # 모의투자 서버로 전송
python bridge.py run    --state ... --mode live  --send                       # 실전 (LIVE_TRADING=YES 필요)
```
권장 순서: dry-run → paper → (충분히 검증 후) live. 장 마감 직전(15:10~15:20)에 실행하면 종가 체결 가정과 가장 가깝습니다.

## 웹 화면으로 쓰기
```bash
cd trader
python webapp.py --fake    # 키 없이 가짜 계좌로 화면 체험 (주문 안 나감)
python webapp.py           # 실제 KIS 연결 (.env 필요)
```
터미널에 나온 주소(`http://127.0.0.1:8765/#토큰`)로 접속 → 내보내기 JSON 올리기 → 서버(모의/실전) 선택 → **현황·주문 계산** → 진입/진입대기 종목과 오늘 낼 주문 확인 → 체크한 주문만 **전송**.
- 내 PC(127.0.0.1)에서만 열리고 접속 토큰이 없으면 거부합니다. 키는 브라우저로 나가지 않습니다.
- 실전 서버는 화면 상단이 빨간 경고로 바뀌고, `LIVE_TRADING=YES`로 켠 서버에서 "실전 주문"을 직접 입력해야 전송됩니다.
- 전송 시 수량·가격은 서버가 다시 계산하므로 화면 값을 조작해도 소용없습니다.
- `--fake`는 중복 방지 기록을 남기지 않아 계산할 때마다 같은 주문이 다시 나옵니다(데모용).

## 대시보드 규칙과의 대응
| 대시보드 | 브리지 |
|---|---|
| 진입대기(체결 0건) | 예정일이 오면 1차 분할 매수 |
| 진입(1건 이상 체결) | 나머지 분할 매수 · 매도 예약 · 손절 감시 |
| 예산/n 씩 분할 | 시장가 `floor(예산/n/현재가)`주 |
| 50% 이상 진입 후 평단 -10% | 실제 계좌 평단 기준 전량 매도, 이후 분할 무효 |
| 매도 예약(기준일+N거래일) | 보유 수량 한도 내에서 매도 |

## 안전장치
- 기본 **dry-run** / 기본 서버 **모의투자**. 실전은 `--mode live --send` + `LIVE_TRADING=YES` 둘 다 필요
- 주문 전 건별 확인(`--yes`로 생략), 1건·1회 총액 상한(`--max-order-krw`, `--max-total-krw`)
- `ledger.json`으로 같은 분할/매도 중복 주문 방지, 장중(평일 09:00~15:20)에만 전송
- 예정일이 `--max-lag-days`(3일) 넘게 지난 건 자동 매수하지 않음

## 한계 (꼭 확인)
- 실제 KIS 서버로는 테스트하지 못했습니다(키 없음). 신호 로직만 `pytest`로 검증. **반드시 모의투자 서버에서 먼저** 돌려 주문 TR ID·응답을 확인하세요. TR ID가 다르면 `KIS_TR_BUY`, `KIS_TR_SELL` 등 환경변수로 덮어씁니다.
- 대시보드 시뮬레이션은 종가 체결 가정, 실제는 시장가 체결이라 가격이 다릅니다. 손절은 장중 1회 실행 시점 기준입니다(상시 감시 아님: cron/작업 스케줄러로 반복 실행).
- 공휴일은 `holidays.txt`(YYYY-MM-DD 줄바꿈)에 적으면 거래일 계산에 반영됩니다.
- 투자 손익 책임은 본인에게 있으며 이 코드는 수익을 보장하지 않습니다.
