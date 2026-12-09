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
