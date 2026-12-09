#!/usr/bin/env python3
"""브리지 웹 화면. 내 PC(127.0.0.1)에서만 열린다.
  python webapp.py            # KIS 연결(.env 필요)
  python webapp.py --fake     # 키 없이 가짜 계좌로 화면 체험
"""
import argparse, json, math, os, secrets, sys, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

import bridge
from signals import plan_orders

FAKE = False
TOKEN = secrets.token_urlsafe(16)
MAX_ORDER, MAX_TOTAL = 3_000_000, 10_000_000


class FakeKIS:
    """데모용: 보유 삼성전자 10주, 시세는 고정."""
    P = {"005930": 100000.0, "000660": 250000.0}
    def holdings(self): return {"005930": {"qty": 10, "avg": 100000.0}}
    def price(self, c): return self.P.get(c, 50000.0)
    def order(self, side, code, qty, limit=None): return {"odno": "FAKE" + secrets.token_hex(3), "time": "000000"}


def broker(mode):
    if FAKE: return FakeKIS()
    from kis import KIS
    miss = [k for k in ("KIS_APPKEY", "KIS_APPSECRET", "KIS_ACCOUNT") if not os.environ.get(k)]
    if miss: raise ValueError(f".env에 {miss} 가 없습니다")
    return KIS(mode, os.environ["KIS_APPKEY"], os.environ["KIS_APPSECRET"], os.environ["KIS_ACCOUNT"], os.environ.get("KIS_PRODUCT", "01"))


def build(body):
    state, mode = body["state"], body.get("mode", "paper")
    if not isinstance(state, dict) or not isinstance(state.get("positions"), list): raise ValueError("모의투자 내보내기 JSON이 아닙니다(positions 없음)")
    ledger = json.loads(bridge.LEDGER.read_text()) if bridge.LEDGER.exists() else {}
    hp = bridge.HERE / "holidays.txt"
    holidays = set(hp.read_text().split()) if hp.exists() else set()
    kis = broker(mode); holdings = kis.holdings()
    g = bridge.classify(state, holdings, ledger)
    state["positions"] = g["enter"] + g["wait"]
    prices = {p["code"]: kis.price(p["code"]) for p in state["positions"]}
    today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    orders = plan_orders(state, holdings, prices, ledger, today, holidays, int(body.get("lag", 3)))
    return kis, ledger, holdings, g, prices, orders


def view(g, holdings, prices):
    row = lambda p: dict(code=p["code"], name=p.get("name", p["code"]), budget=p["budget"], n=p["n"], price=prices.get(p["code"]), held=holdings.get(p["code"]))
    return {"enter": [row(p) for p in g["enter"]], "wait": [row(p) for p in g["wait"]], "end": [p.get("name", p["code"]) for p in g["end"]]}


def api_plan(body):
    _, _, holdings, g, prices, orders = build(body)
    for o in orders: o["amt"] = round(o["qty"] * o["ref_price"])
    return {"groups": view(g, holdings, prices), "orders": orders, "fake": FAKE}


def api_send(body):
    mode, now = body.get("mode", "paper"), datetime.now(ZoneInfo("Asia/Seoul"))
    if not FAKE:
        if now.weekday() >= 5 or not (9 * 60 <= now.hour * 60 + now.minute <= 15 * 60 + 20): raise ValueError("장중(평일 09:00~15:20 KST)이 아닙니다")
        if mode == "live":
            if os.environ.get("LIVE_TRADING") != "YES": raise ValueError("실전은 환경변수 LIVE_TRADING=YES 로 서버를 다시 켜야 합니다")
            if body.get("confirm") != "실전 주문": raise ValueError("확인 문구가 일치하지 않습니다")
    kis, ledger, _, _, _, orders = build(body)      # 수량·가격은 서버가 다시 계산(클라이언트 값 불신)
    want, total, out = set(body.get("keys", [])), 0, []
    for o in orders:
        if o["key"] not in want: continue
        amt = o["qty"] * o["ref_price"]
        if o["side"] == "buy":
            if amt > MAX_ORDER or total + amt > MAX_TOTAL: out.append({"key": o["key"], "ok": False, "msg": "금액 상한 초과"}); continue
            total += amt
        try:
            res = kis.order(o["side"], o["code"], o["qty"])
        except Exception as e:
            out.append({"key": o["key"], "ok": False, "msg": str(e)}); continue
        ledger.setdefault("done", {})[o["key"]] = {"at": now.isoformat(), "qty": o["qty"], "px": o["ref_price"], **res}
        if o["key"].endswith(":stop"): ledger.setdefault("stopped", {})[o["code"]] = now.date().isoformat()
        if not FAKE: bridge.LEDGER.write_text(json.dumps(ledger, ensure_ascii=False, indent=1))
        out.append({"key": o["key"], "ok": True, "msg": f"접수 {res.get('odno')}"})
    return {"results": out}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, data, ctype="application/json"):
        b = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8"); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)
    def _host_ok(self): return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")   # DNS rebinding 방지
    def do_GET(self):
        if not self._host_ok(): return self._send(403, {"error": "forbidden"})
        self._send(200, (bridge.HERE / "web.html").read_bytes(), "text/html")
    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != TOKEN: return self._send(403, {"error": "토큰이 맞지 않습니다. 터미널에 출력된 주소로 접속하세요"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            fn = {"/api/plan": api_plan, "/api/send": api_send}[self.path]
            self._send(200, fn(body))
        except Exception as e:
            self._send(400, {"error": str(e)})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--fake", action="store_true"); ap.add_argument("--port", type=int, default=8765); ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args(); FAKE = a.fake; bridge.load_env()
    if FAKE: bridge.LEDGER = bridge.HERE / "ledger.fake.json"
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    url = f"http://127.0.0.1:{a.port}/#{TOKEN}"
    print(("[데모 모드: 가짜 계좌] " if FAKE else "") + "접속 주소: " + url + "\n종료: Ctrl+C")
    if not a.no_open: webbrowser.open(url)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
