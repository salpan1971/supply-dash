"""모의투자 기록(state) + 실제 잔고/시세  ->  오늘 내야 할 주문 목록.
대시보드 index.html 의 simulate() 규칙을 그대로 따른다:
  - 분할 진입: 예산/n 씩, 정해진 날 종가 근처에서 매수
  - 전체의 50%(ceil(n*0.5)) 이상 체결된 뒤 평균단가 -10% 이탈 시 전량 손절, 이후 분할 진입 무효
  - 매도 예약: 기준일 + off 거래일에 qty 주 매도
"""
import math
from datetime import date, timedelta

ACT, STOP = 0.5, 0.10


def is_trading_day(d, holidays):
    return d.weekday() < 5 and d.isoformat() not in holidays


def add_trading_days(d, n, holidays):
    while not is_trading_day(d, holidays):   # 휴장일이면 다음 거래일로
        d += timedelta(days=1)
    while n > 0:
        d += timedelta(days=1)
        if is_trading_day(d, holidays):
            n -= 1
    return d


def buy_dates(pos, holidays):
    """각 분할 차수의 예정일(date | None)"""
    n, start = pos["n"], pos.get("start")
    if not start:
        return [None] * n
    s = date.fromisoformat(start)
    if pos.get("mode") == "equal":
        return [add_trading_days(s, i * (pos.get("gap") or 1), holidays) for i in range(n)]
    buys = pos.get("buys") or []
    out = [s]
    for i in range(1, n):
        v = buys[i] if i < len(buys) else None
        out.append(date.fromisoformat(v) if v else None)
    return out


def plan_orders(state, holdings, prices, ledger, today, holidays=frozenset(), max_lag_days=3):
    """returns list of dict(key, code, name, side, qty, ref_price, why). ledger 는 변경하지 않는다."""
    orders, done = [], ledger.setdefault("done", {})
    for pos in state.get("positions", []):
        code, n = pos["code"], pos["n"]
        price = prices.get(code)
        if not price:
            continue
        held = holdings.get(code, {"qty": 0, "avg": 0})
        stopped = ledger.setdefault("stopped", {}).get(code)
        filled = sum(1 for k in done if k.startswith(f"{code}:buy:"))

        # 1) 손절: 50% 이상 진입 후 평균단가 -10% 이탈
        if not stopped and held["qty"] > 0 and filled >= math.ceil(n * ACT) and held["avg"] \
                and price <= held["avg"] * (1 - STOP):
            orders.append(dict(key=f"{code}:stop", code=code, name=pos.get("name", code), side="sell",
                               qty=held["qty"], ref_price=price,
                               why=f"손절: 현재가 {price:,.0f} <= 평단 {held['avg']:,.0f} x {1 - STOP:.2f}"))
            continue
        if stopped:
            continue

        # 2) 분할 매수
        amt = pos["budget"] / n
        for i, d in enumerate(buy_dates(pos, holidays)):
            key = f"{code}:buy:{i}"
            if d is None or key in done or d > today or (today - d).days > max_lag_days:
                continue
            qty = int(amt // price)
            if qty > 0:
                orders.append(dict(key=key, code=code, name=pos.get("name", code), side="buy", qty=qty,
                                   ref_price=price, why=f"{i + 1}/{n}차 분할매수 (예정일 {d})"))

        # 3) 매도 예약
        avail = held["qty"]
        for k, o in enumerate(pos.get("sells") or []):
            key = f"{code}:sell:{k}"
            if not o.get("d") or key in done:
                continue
            due = add_trading_days(date.fromisoformat(o["d"]), o.get("off") or 0, holidays)
            if due > today or (today - due).days > max_lag_days:
                continue
            qty = min(int(o.get("qty") or 0), avail)
            if qty > 0:
                avail -= qty
                orders.append(dict(key=key, code=code, name=pos.get("name", code), side="sell", qty=qty,
                                   ref_price=price, why=f"매도 예약 #{k + 1} (예정일 {due})"))
    return orders
