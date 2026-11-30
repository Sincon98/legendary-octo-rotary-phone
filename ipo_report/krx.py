"""KRX Open API (openapi.krx.co.kr) 클라이언트.

인증키는 환경의 네트워크 비밀값으로 저장돼 있어 프록시가 AUTH_KEY 헤더를 넣는다.
코드에는 키가 없다. 각 API 는 openapi.krx.co.kr 에서 '이용 신청'이 승인돼야 쓸 수 있다.

  유가증권 종목기본정보   sto/stk_isu_base_info   (상장일 LIST_DD, 상장주식수, 액면가, 증권구분)
  코스닥 종목기본정보     sto/ksq_isu_base_info
  유가증권 일별매매정보   sto/stk_bydd_trd        (시고저종, 거래량·대금, 시가총액)
  코스닥 일별매매정보     sto/ksq_bydd_trd

네이버보다 공식 자료라 상장일·시가총액·상장주식수의 기준 출처로 쓰고, 실패하면 네이버로 대신한다.
"""
from __future__ import annotations

import requests

BASE = "https://data-dbg.krx.co.kr/svc/apis"
UA = "kr-ipo-report/1.0 (personal research script)"
MARKET_EP = {
    "KOSPI": ("sto/stk_isu_base_info", "sto/stk_bydd_trd"),
    "KOSDAQ": ("sto/ksq_isu_base_info", "sto/ksq_bydd_trd"),
}


class KrxError(RuntimeError):
    pass


def _get(endpoint: str, bas_dd: str) -> list[dict]:
    r = requests.get(f"{BASE}/{endpoint}", params={"basDd": bas_dd}, headers={"User-Agent": UA}, timeout=30)
    try:
        d = r.json()
    except ValueError:
        raise KrxError(f"{endpoint}: HTTP {r.status_code}, JSON 아님")
    if r.status_code != 200 or "OutBlock_1" not in d:
        raise KrxError(f"{endpoint}: HTTP {r.status_code} {d.get('respMsg', '')}".strip())
    return d["OutBlock_1"]


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def base_info(market: str, bas_dd: str) -> dict[str, dict]:
    """{단축코드: {name, listed(YYYYMMDD), shares, par, group, kind}}"""
    out = {}
    for r in _get(MARKET_EP[market][0], bas_dd):
        code = r.get("ISU_SRT_CD")
        if not code:
            continue
        out[code] = {
            "name": r.get("ISU_ABBRV") or r.get("ISU_NM"),
            "listed": (r.get("LIST_DD") or "").replace("/", "").replace("-", "") or None,
            "shares": _num(r.get("LIST_SHRS")),
            "par": _num(r.get("PARVAL")),
            "group": r.get("SECUGRP_NM"),
            "kind": r.get("KIND_STKCERT_TP_NM"),
            "market": market,
        }
    return out


def daily(market: str, bas_dd: str) -> dict[str, dict]:
    """{단축코드: {close, open, high, low, volume, value, mcap, chg_pct}} (해당일 전 종목)"""
    out = {}
    for r in _get(MARKET_EP[market][1], bas_dd):
        out[r["ISU_CD"]] = {
            "name": r.get("ISU_NM"),
            "close": _num(r.get("TDD_CLSPRC")),
            "open": _num(r.get("TDD_OPNPRC")),
            "high": _num(r.get("TDD_HGPRC")),
            "low": _num(r.get("TDD_LWPRC")),
            "volume": _num(r.get("ACC_TRDVOL")),
            "value": _num(r.get("ACC_TRDVAL")),
            "mcap": _num(r.get("MKTCAP")),
            "chg_pct": _num(r.get("FLUC_RT")),
            "shares": _num(r.get("LIST_SHRS")),
        }
    return out


def check(bas_dd: str) -> dict[str, str]:
    """4개 API 승인 상태: 'ok (N건)' 또는 KRX 오류 메시지 ('Unauthorized Key' = 키 문제, 'Unauthorized API Call' = 이용 신청 미승인)."""
    out = {}
    for market, eps in MARKET_EP.items():
        for ep in eps:
            try:
                out[ep] = f"ok ({len(_get(ep, bas_dd))}건)"
            except KrxError as e:
                out[ep] = str(e).split(": ", 1)[-1]
            except requests.RequestException as e:
                out[ep] = f"접속 실패: {e.__class__.__name__}"
    return out
