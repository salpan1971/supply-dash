from datetime import date
from signals import plan_orders

S = lambda **k: {"positions": [dict(code="005930", name="삼성전자", budget=4_000_000, n=4, mode="equal", gap=1, start="2026-12-07", buys=[None]*4, sells=[], **k)]}
T = date(2026, 12, 9)

def test_equal_buys_due():
    o = plan_orders(S(), {}, {"005930": 100000}, {}, T)
    assert [x["key"] for x in o] == ["005930:buy:0", "005930:buy:1", "005930:buy:2"] and o[0]["qty"] == 10

def test_idempotent():
    led = {"done": {"005930:buy:0": {}, "005930:buy:1": {}}}
    assert [x["key"] for x in plan_orders(S(), {"005930": {"qty": 20, "avg": 100000}}, {"005930": 100000}, led, T)] == ["005930:buy:2"]

def test_stop_after_half_filled():
    led = {"done": {"005930:buy:0": {}, "005930:buy:1": {}}}
    o = plan_orders(S(), {"005930": {"qty": 20, "avg": 100000}}, {"005930": 89000}, led, T)
    assert len(o) == 1 and o[0]["side"] == "sell" and o[0]["qty"] == 20

def test_no_stop_below_half():
    led = {"done": {"005930:buy:0": {}}}
    o = plan_orders(S(), {"005930": {"qty": 10, "avg": 100000}}, {"005930": 80000}, led, T)
    assert all(x["side"] == "buy" for x in o)

def test_scheduled_sell_clamped():
    st = S(); st["positions"][0]["sells"] = [{"d": "2026-12-09", "off": 0, "qty": 50}]
    led = {"done": {f"005930:buy:{i}": {} for i in range(4)}}
    o = plan_orders(st, {"005930": {"qty": 30, "avg": 100000}}, {"005930": 100000}, led, T)
    assert o[0]["side"] == "sell" and o[0]["qty"] == 30
