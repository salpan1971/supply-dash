#!/usr/bin/env python3
"""모의투자 탭의 '진입' / '진입대기' 종목을 한국투자증권 계좌로 연결하는 브리지.

  python bridge.py status --state supply-sim-backup.json     # 두 그룹 현황만 보기(주문 없음)
  python bridge.py run    --state supply-sim-backup.json     # 기본 dry-run: 낼 주문만 출력
  python bridge.py run --state ... --mode paper --send       # KIS 모의투자 서버로 실제 전송
  python bridge.py run --state ... --mode live  --send       # 실전(실제 돈). LIVE_TRADING=YES 필요
"""
import argparse, json, os, sys, urllib.request
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from signals import plan_orders

HERE = Path(__file__).parent
LEDGER = HERE / "ledger.json"


def load_env():
    f = HERE / ".env"
    if f.exists():
        for ln in f.read_text().splitlines():
            if "=" in ln and not ln.lstrip().startswith("#"):
                k, v = ln.split("=", 1); os.environ.setdefault(k.strip(), v.strip())


def load_state(src):
    if src.startswith("http"):
        with urllib.request.urlopen(src, timeout=10) as r: return json.load(r)
    return json.loads(Path(src).read_text())


def classify(state, holdings, ledger):
    """진입 / 진입대기 / 종료 로 나눈다(대시보드 '진입 대기' 판정과 같은 기준: 체결이 한 번도 없으면 대기)."""
    g = {"enter": [], "wait": [], "end": []}
    for p in state.get("positions", []):
        c = p["code"]
        if ledger.get("stopped", {}).get(c): g["end"].append(p); continue
        if holdings.get(c) or any(k.startswith(f"{c}:buy:") for k in ledger.get("done", {})): g["enter"].append(p)
        else: g["wait"].append(p)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "run"])
    ap.add_argument("--state", required=True, help="내보내기 JSON 경로 또는 api/state URL")
    ap.add_argument("--mode", choices=["paper", "live"], default="paper", help="KIS 서버(기본 모의투자)")
    ap.add_argument("--send", action="store_true", help="없으면 dry-run(주문 전송 안 함)")
    ap.add_argument("--yes", action="store_true", help="주문별 확인 질문 생략")
    ap.add_argument("--max-order-krw", type=int, default=3_000_000, help="1건당 금액 상한")
    ap.add_argument("--max-total-krw", type=int, default=10_000_000, help="1회 실행 총액 상한")
    ap.add_argument("--max-lag-days", type=int, default=3)
    ap.add_argument("--only", help="특정 종목코드만")
    a = ap.parse_args()
    load_env()

    from kis import KIS
    now = datetime.now(ZoneInfo("Asia/Seoul")); today = now.date()
    state = load_state(a.state)
    if a.only: state["positions"] = [p for p in state["positions"] if p["code"] == a.only]
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    holidays = set(filter(None, (HERE / "holidays.txt").read_text().split())) if (HERE / "holidays.txt").exists() else set()

    need = ["KIS_APPKEY", "KIS_APPSECRET", "KIS_ACCOUNT"]
    miss = [k for k in need if not os.environ.get(k)]
    if miss: sys.exit(f"환경변수 누락: {miss}  (.env.example 참고)")
    kis = KIS(a.mode, os.environ["KIS_APPKEY"], os.environ["KIS_APPSECRET"], os.environ["KIS_ACCOUNT"], os.environ.get("KIS_PRODUCT", "01"))
    holdings = kis.holdings()
    g = classify(state, holdings, ledger)
    print(f"[{a.mode}] 진입 {len(g['enter'])} · 진입대기 {len(g['wait'])} · 종료 {len(g['end'])}")
    for t, k in (("진입", "enter"), ("진입대기", "wait")):
        for p in g[k]:
            h = holdings.get(p["code"]); print(f"  {t:4} {p['name']}({p['code']}) 예산 {p['budget']:,} x{p['n']}분할" + (f" · 보유 {h['qty']}주 평단 {h['avg']:,.0f}" if h else ""))
    if a.cmd == "status": return

    state["positions"] = g["enter"] + g["wait"]          # 종료 종목은 주문 대상에서 제외
    prices = {p["code"]: kis.price(p["code"]) for p in state["positions"]}
    orders = plan_orders(state, holdings, prices, ledger, today, holidays, a.max_lag_days)
    if not orders: print("오늘 낼 주문 없음"); return

    if a.send:
        if now.weekday() >= 5 or not (9 * 60 <= now.hour * 60 + now.minute <= 15 * 60 + 20): sys.exit("장중(평일 09:00~15:20 KST)이 아닙니다.")
        if a.mode == "live" and os.environ.get("LIVE_TRADING") != "YES": sys.exit("실전 모드는 환경변수 LIVE_TRADING=YES 가 필요합니다.")
    total = 0
    for o in orders:
        amt = o["qty"] * o["ref_price"]
        tag = "매수" if o["side"] == "buy" else "매도"
        print(f"  → {tag} {o['name']}({o['code']}) {o['qty']}주 ≈{amt:,.0f}원  {o['why']}")
        if o["side"] == "buy":
            if amt > a.max_order_krw or total + amt > a.max_total_krw: print("    ✗ 금액 상한 초과, 건너뜀"); continue
            total += amt
        if not a.send: continue
        if not a.yes and input("    전송할까요? [y/N] ").lower() != "y": continue
        res = kis.order(o["side"], o["code"], o["qty"])
        print("    ✓ 접수", res)
        ledger.setdefault("done", {})[o["key"]] = {"at": now.isoformat(), "qty": o["qty"], "px": o["ref_price"], **res}
        if o["key"].endswith(":stop"): ledger.setdefault("stopped", {})[o["code"]] = today.isoformat()
        LEDGER.write_text(json.dumps(ledger, ensure_ascii=False, indent=1))
    if not a.send: print("\n(dry-run: 주문을 보내지 않았습니다. --send 를 붙여야 전송됩니다)")


if __name__ == "__main__":
    main()
