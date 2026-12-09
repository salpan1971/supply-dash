"""한국투자증권 Open API (REST) 어댑터. 실전/모의 도메인을 mode 로 구분한다.
TR ID 는 증권사가 바꾸는 일이 있으니 환경변수 KIS_TR_* 로 덮어쓸 수 있다.
문서: https://apiportal.koreainvestment.com"""
import json, os, time
from pathlib import Path
import requests

HOSTS = {"paper": "https://openapivts.koreainvestment.com:29443", "live": "https://openapi.koreainvestment.com:9443"}
TR = {  # (paper, live)
    "buy": ("VTTC0012U", "TTTC0012U"), "sell": ("VTTC0011U", "TTTC0011U"),
    "balance": ("VTTC8434R", "TTTC8434R"), "price": ("FHKST01010100", "FHKST01010100"),
}


class KIS:
    def __init__(self, mode, appkey, secret, account, product="01", cache=Path(__file__).with_name(".token.json")):
        assert mode in HOSTS
        self.mode, self.k, self.s, self.cano, self.prdt, self.cache = mode, appkey, secret, account, product, cache
        self.host, self._tok = HOSTS[mode], None

    def _tr(self, name):
        return os.environ.get(f"KIS_TR_{name.upper()}") or TR[name][0 if self.mode == "paper" else 1]

    def _token(self):
        if self._tok:
            return self._tok
        try:
            c = json.loads(self.cache.read_text())
            if c["mode"] == self.mode and c["key"] == self.k[:8] and c["exp"] > time.time() + 600:
                self._tok = c["token"]; return self._tok
        except Exception:
            pass
        r = requests.post(self.host + "/oauth2/tokenP", json={"grant_type": "client_credentials", "appkey": self.k, "appsecret": self.s}, timeout=10)
        r.raise_for_status(); j = r.json()
        self._tok = j["access_token"]
        self.cache.write_text(json.dumps({"mode": self.mode, "key": self.k[:8], "token": self._tok, "exp": time.time() + int(j.get("expires_in", 80000))}))
        os.chmod(self.cache, 0o600)
        return self._tok

    def _h(self, tr):
        return {"authorization": "Bearer " + self._token(), "appkey": self.k, "appsecret": self.s, "tr_id": tr, "custtype": "P", "content-type": "application/json; charset=utf-8"}

    def _check(self, r):
        r.raise_for_status(); j = r.json()
        if j.get("rt_cd") not in (None, "0"):
            raise RuntimeError(f"KIS 오류 {j.get('msg_cd')}: {j.get('msg1')}")
        return j

    def price(self, code):
        r = requests.get(self.host + "/uapi/domestic-stock/v1/quotations/inquire-price", headers=self._h(self._tr("price")),
                         params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}, timeout=10)
        return float(self._check(r)["output"]["stck_prpr"])

    def holdings(self):
        out, fk, nk = {}, "", ""
        while True:
            r = requests.get(self.host + "/uapi/domestic-stock/v1/trading/inquire-balance", headers=self._h(self._tr("balance")), timeout=10,
                             params={"CANO": self.cano, "ACNT_PRDT_CD": self.prdt, "AFHR_FLPR_YN": "N", "OFL_YN": "", "INQR_DVSN": "02", "UNPR_DVSN": "01",
                                     "FUND_STTL_ICLD_YN": "N", "FNCG_AMT_AUTO_RDPT_YN": "N", "PRCS_DVSN": "00", "CTX_AREA_FK100": fk, "CTX_AREA_NK100": nk})
            j = self._check(r)
            for x in j.get("output1", []):
                if int(x["hldg_qty"]) > 0:
                    out[x["pdno"]] = {"qty": int(x["hldg_qty"]), "avg": float(x["pchs_avg_pric"])}
            if r.headers.get("tr_cont") not in ("M", "F"):
                return out
            fk, nk = j.get("ctx_area_fk100", ""), j.get("ctx_area_nk100", "")

    def order(self, side, code, qty, limit=None):
        body = {"CANO": self.cano, "ACNT_PRDT_CD": self.prdt, "PDNO": code, "ORD_DVSN": "00" if limit else "01",
                "ORD_QTY": str(int(qty)), "ORD_UNPR": str(int(limit)) if limit else "0"}
        r = requests.post(self.host + "/uapi/domestic-stock/v1/trading/order-cash", headers=self._h(self._tr(side)), data=json.dumps(body), timeout=10)
        j = self._check(r)
        return {"odno": j["output"].get("ODNO"), "time": j["output"].get("ORD_TMD")}
