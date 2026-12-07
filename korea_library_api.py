"""
korea_library_api.py : 전국도서관표준데이터로 경상남도·경상북도 도서관 목록을 가져오는 프로그램

경남과 경북은 도 전체 도서관 목록을 주는 Open API가 따로 없어서,
공공데이터포털 「전국도서관표준데이터」 Open API를 시도명으로 걸러 쓴다.

- 요청 주소: https://api.data.go.kr/openapi/tn_pubr_public_lbrry_api
- 요청 변수: serviceKey, pageNo, numOfRows, type=json, ctprvnNm(시도명)
- 인증키: 환경변수 datagokr_libary_APIKEY (없으면 DATA_GO_KR_BUSAN_LIB_API)
  공공데이터포털 인증키는 계정마다 하나이고, API마다 「활용신청」을 해야 쓸 수 있다.
- 인증키 없이 쓰려면 포털에서 내려받은 「전국도서관표준데이터.csv」를 이 폴더에 두면 된다.

단독 시험:
    python korea_library_api.py 경상남도 창원시
    python korea_library_api.py 경상북도
"""

import csv
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

import requests

API_URL = "https://api.data.go.kr/openapi/tn_pubr_public_lbrry_api"
API_ENVS = ("datagokr_libary_APIKEY", "DATA_GO_KR_BUSAN_LIB_API")
CSV_FILE = Path(__file__).with_name("전국도서관표준데이터.csv")

# 시도별 시군 목록 (펼침 메뉴에 쓴다. 군위군은 2023년에 대구광역시로 편입)
SIGUNGU = {
    "경상남도": ["창원시", "진주시", "통영시", "사천시", "김해시", "밀양시", "거제시", "양산시",
              "의령군", "함안군", "창녕군", "고성군", "남해군", "하동군", "산청군", "함양군",
              "거창군", "합천군"],
    "경상북도": ["포항시", "경주시", "김천시", "안동시", "구미시", "영주시", "영천시", "상주시",
              "문경시", "경산시", "의성군", "청송군", "영양군", "영덕군", "청도군", "고령군",
              "성주군", "칠곡군", "예천군", "봉화군", "울진군", "울릉군"],
}

# 같은 항목의 API 이름(영문)과 CSV 머리글(한글)을 함께 적어 둔다.
FIELDS = {
    "name": ("lbrryNm", "도서관명"),
    "sido": ("ctprvnNm", "시도명"),
    "area": ("signguNm", "시군구명"),
    "kind": ("lbrrySe", "도서관유형"),
    "closed": ("closeDay", "휴관일"),
    "open": ("weekdayOperOpenHhmm", "평일운영시작시각"),
    "close": ("weekdayOperColseHhmm", "weekdayOperCloseHhmm", "평일운영종료시각"),
    "addr": ("rdnmadr", "소재지도로명주소"),
    "tel": ("phoneNumber", "도서관전화번호"),
    "homepage": ("homepageUrl", "홈페이지주소"),
    "lat": ("latitude", "위도"),
    "lng": ("longitude", "경도"),
}


def _read_secret(name):
    """환경변수에서 먼저 찾고, 없으면 Streamlit 설정 파일(.streamlit/secrets.toml)에서 찾는다."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    try:
        import streamlit as st
        return str(st.secrets.get(name, "")).strip()
    except Exception:   # 설정 파일이 없거나 Streamlit 밖에서 실행할 때
        return ""


def get_api_key():
    """공공데이터포털 인증키를 읽는다. 인코딩 키(%2B 등)를 넣어도 되도록 한 번 풀어서 쓴다."""
    for name in API_ENVS:
        key = _read_secret(name)
        if key:
            return unquote(key) if "%" in key else key
    return ""


def has_csv():
    """내려받은 전국도서관표준데이터 CSV 파일이 폴더에 있는지."""
    return CSV_FILE.exists()


def _pick(raw, names):
    """여러 후보 이름 가운데 값이 있는 첫 항목을 돌려준다."""
    for n in names:
        v = raw.get(n)
        if v not in (None, ""):
            return str(v).strip()
    return ""


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_library(raw):
    """API 항목이나 CSV 한 줄을 프로그램에서 쓰는 모양으로 바꾼다(서울 프로그램과 같은 키 이름)."""
    v = {k: _pick(raw, names) for k, names in FIELDS.items()}
    op_time = f"평일 {v['open']}~{v['close']}" if v["open"] else ""
    return {
        "sido": v["sido"], "area": v["area"], "name": v["name"], "addr": v["addr"],
        "tel": v["tel"], "homepage": v["homepage"], "kind": v["kind"],
        "op_time": op_time, "closed": v["closed"],
        "api_lat": _to_float(v["lat"]), "api_lng": _to_float(v["lng"]),
    }


def _find_items(data):
    """JSON 안 어디에 있든 도서관 항목(lbrryNm이 있는 dict)을 모두 찾는다."""
    if isinstance(data, dict):
        if "lbrryNm" in data:
            return [data]
        return [x for v in data.values() for x in _find_items(v)]
    if isinstance(data, list):
        return [x for v in data for x in _find_items(v)]
    return []


def _find_value(data, key):
    """JSON 안에서 key의 첫 값(글자나 숫자)을 찾는다."""
    if isinstance(data, dict):
        if key in data and not isinstance(data[key], (dict, list)):
            return data[key]
        for v in data.values():
            r = _find_value(v, key)
            if r is not None:
                return r
    elif isinstance(data, list):
        for v in data:
            r = _find_value(v, key)
            if r is not None:
                return r
    return None


def parse_response(text):
    """API 응답 글을 읽어 (항목 목록, 전체 개수)를 돌려준다. 오류면 RuntimeError."""
    try:
        data = json.loads(text)
    except ValueError:
        root = ET.fromstring(text)
        msg = root.findtext(".//returnAuthMsg") or root.findtext(".//resultMsg")
        raise RuntimeError(f"API 오류: {msg}")
    err = _find_value(data, "returnAuthMsg")
    if err:
        raise RuntimeError(f"API 오류: {err} ({_find_value(data, 'errMsg')})")
    code = _find_value(data, "resultCode")
    if code is not None and str(code) not in ("00", "0"):
        raise RuntimeError(f"API 오류({code}): {_find_value(data, 'resultMsg')}")
    items = [_to_library(i) for i in _find_items(data)]
    return items, int(_find_value(data, "totalCount") or len(items))


def fetch_from_api(sido, api_key=None, rows=1000):
    """Open API로 한 시도의 도서관 전체를 가져온다(1,000건씩 나눠 요청)."""
    key = api_key or get_api_key()
    if not key:
        raise ValueError("인증키가 없어요. 환경변수 datagokr_libary_APIKEY를 등록해 주세요.")
    libraries, page = [], 1
    while True:
        params = {"serviceKey": key, "pageNo": page, "numOfRows": rows, "type": "json", "ctprvnNm": sido}
        r = requests.get(API_URL, params=params, timeout=20)
        try:
            items, total = parse_response(r.text)   # 오류 응답이면 여기서 이유를 알려 준다
        except (ValueError, ET.ParseError):
            r.raise_for_status()
            raise
        libraries += items
        if not items or len(libraries) >= total:
            break
        page += 1
    return libraries


def fetch_from_csv(sido):
    """내려받은 CSV 파일에서 한 시도의 도서관을 읽는다(포털 파일은 보통 CP949 인코딩)."""
    for enc in ("utf-8-sig", "cp949"):
        try:
            with open(CSV_FILE, encoding=enc, newline="") as f:
                rows = list(csv.DictReader(f))
            break
        except UnicodeDecodeError:
            continue
    else:
        raise RuntimeError("CSV 파일의 인코딩을 읽지 못했어요.")
    return [_to_library(r) for r in rows if (r.get("시도명") or "").strip() == sido]


def fetch_libraries(sido, sigungu=None, api_key=None):
    """한 시도(경상남도, 경상북도)의 도서관 목록. sigungu를 주면 그 시군만 남긴다.

    인증키가 있으면 Open API, 없으면 CSV 파일을 쓴다.
    시군구명이 「창원시 의창구」처럼 구까지 들어 있어도 앞부분으로 거른다.
    """
    if api_key or get_api_key():
        libraries = fetch_from_api(sido, api_key)
    elif has_csv():
        libraries = fetch_from_csv(sido)
    else:
        raise ValueError("인증키가 없어요. 환경변수 datagokr_libary_APIKEY를 등록하거나 "
                         "전국도서관표준데이터.csv를 프로그램 폴더에 넣어 주세요.")
    if sigungu:
        libraries = [lib for lib in libraries
                     if lib["area"].startswith(sigungu) or sigungu in lib["addr"].split()[:3]]
    return libraries


# ---------------------------------------------------------------
# 단독 시험: python korea_library_api.py 경상남도 [시군]
# ---------------------------------------------------------------
if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    sido = sys.argv[1] if len(sys.argv) > 1 else "경상남도"
    sigungu = sys.argv[2] if len(sys.argv) > 2 else None
    if sido not in SIGUNGU:
        print(f"가능한 시도: {', '.join(SIGUNGU)}")
        sys.exit(1)

    print("자료 출처:", "Open API" if get_api_key() else ("CSV 파일" if has_csv() else "없음"))
    libs = fetch_libraries(sido, sigungu)
    print(f"{sido} {sigungu or '전체'} 도서관 {len(libs)}곳")
    for i, lib in enumerate(libs[:20], 1):
        print(f"{i:2d}. [{lib['area']}] {lib['name']} ({lib['kind']})\n    주소: {lib['addr']}  전화: {lib['tel']}\n"
              f"    {lib['op_time']}  휴관: {lib['closed']}  좌표: {lib['api_lat']}, {lib['api_lng']}")
    if len(libs) > 20:
        print(f"... 외 {len(libs) - 20}곳")
