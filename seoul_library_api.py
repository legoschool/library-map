"""
seoul_library_api.py : 서울 열린데이터광장 Open API에서 공공도서관 목록을 가져오는 프로그램

- 서울 열린데이터광장(data.seoul.go.kr) 「서울시 공공도서관 현황정보」(SeoulPublicLibraryInfo)
- 요청 주소: http://openapi.seoul.go.kr:8088/{인증키}/json/SeoulPublicLibraryInfo/{시작}/{끝}/
  한 번에 최대 1,000건. 구 이름으로 거르는 요청 변수가 없어서 전체를 받아 구별로 거른다.
- 인증키는 환경변수 seoul_libary_APIKEY 에서 읽는다.
  없으면 시험용 키 "sample"을 쓴다(한 번에 5건까지, 실제 자료 강남구 5곳).
- 응답 항목: LBRRY_NAME(도서관명), CODE_VALUE(구), ADRES(주소), TEL_NO(전화번호),
             HMPG_URL(홈페이지), OP_TIME(운영시간), FDRM_CLOSE_DATE(휴관일),
             LBRRY_SE_NAME(도서관 구분), XCNTS(위도), YDNTS(경도)

단독 시험:
    python seoul_library_api.py 강남구
"""

import os
import sys
import xml.etree.ElementTree as ET

import requests

SERVICE = "SeoulPublicLibraryInfo"
API_URL = "http://openapi.seoul.go.kr:8088/{key}/json/" + SERVICE + "/{start}/{end}/"
API_ENV = "seoul_libary_APIKEY"
SAMPLE_KEY = "sample"   # 열린데이터광장이 공개한 시험용 키(5건까지)

# 서울특별시의 자치구 25곳 (펼침 메뉴에 쓴다)
SEOUL_GU = [
    "강남구", "강동구", "강북구", "강서구", "관악구", "광진구", "구로구", "금천구",
    "노원구", "도봉구", "동대문구", "동작구", "마포구", "서대문구", "서초구", "성동구",
    "성북구", "송파구", "양천구", "영등포구", "용산구", "은평구", "종로구", "중구", "중랑구",
]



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
    """인증키를 읽는다(환경변수 -> secrets.toml). 없으면 빈 문자열."""
    return _read_secret(API_ENV)


def _to_float(value):
    """좌표 글자를 숫자로 바꾼다. 비어 있거나 잘못된 값이면 None."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_library(raw):
    """API 항목 하나를 프로그램에서 쓰는 모양으로 바꾼다(부산 프로그램과 같은 키 이름)."""
    return {
        "area": (raw.get("CODE_VALUE") or "").strip(),
        "name": (raw.get("LBRRY_NAME") or "").strip(),
        "addr": (raw.get("ADRES") or "").strip(),
        "tel": (raw.get("TEL_NO") or "").strip(),
        "homepage": (raw.get("HMPG_URL") or "").strip(),
        "kind": (raw.get("LBRRY_SE_NAME") or "").strip(),
        "op_time": (raw.get("OP_TIME") or "").strip(),
        "closed": (raw.get("FDRM_CLOSE_DATE") or "").strip(),
        "api_lat": _to_float(raw.get("XCNTS")),   # API가 함께 주는 좌표(비교용)
        "api_lng": _to_float(raw.get("YDNTS")),
    }


def parse_response(text):
    """API 응답 글을 읽어 (항목 목록, 전체 개수)를 돌려준다. 오류면 RuntimeError."""
    text = text.strip()
    if text.startswith("<"):
        # 인증키 오류, 요청 범위 오류 등은 JSON을 요청해도 XML로 온다.
        root = ET.fromstring(text)
        raise RuntimeError(f"API 오류({root.findtext('CODE')}): {root.findtext('MESSAGE', '').strip()}")

    import json
    data = json.loads(text)
    body = data.get(SERVICE)
    if body is None:   # {"RESULT": {...}} 꼴의 오류
        result = data.get("RESULT", {})
        raise RuntimeError(f"API 오류({result.get('CODE')}): {result.get('MESSAGE')}")
    result = body.get("RESULT", {})
    if result.get("CODE") != "INFO-000":
        raise RuntimeError(f"API 오류({result.get('CODE')}): {result.get('MESSAGE')}")
    items = [_to_library(r) for r in body.get("row", [])]
    return items, int(body.get("list_total_count", len(items)))


def fetch_all(api_key=None):
    """서울시 공공도서관 전체 목록을 가져온다(1,000건씩 나눠 요청)."""
    key = api_key or get_api_key() or SAMPLE_KEY
    step = 5 if key == SAMPLE_KEY else 1000
    libraries, start = [], 1
    while True:
        url = API_URL.format(key=key, start=start, end=start + step - 1)
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        items, total = parse_response(r.text)
        libraries += items
        # 시험용 키는 5건만 받을 수 있으므로 한 번에서 멈춘다.
        if key == SAMPLE_KEY or not items or len(libraries) >= total:
            break
        start += step
    return libraries


def fetch_libraries(gu=None, api_key=None):
    """선택한 구의 도서관 목록을 돌려준다. gu가 없으면 전체.

    돌려주는 값: [{"area", "name", "addr", "tel", "homepage", "kind",
                   "op_time", "closed", "api_lat", "api_lng"}, ...]
    """
    libraries = fetch_all(api_key)
    if gu:
        libraries = [lib for lib in libraries if lib["area"] == gu]
    return libraries


# ---------------------------------------------------------------
# 단독 시험: python seoul_library_api.py [구 이름]
# ---------------------------------------------------------------
if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    gu = sys.argv[1] if len(sys.argv) > 1 else "강남구"
    if gu not in SEOUL_GU:
        print(f"'{gu}'는 서울의 자치구가 아니에요. 가능한 값: {', '.join(SEOUL_GU)}")
        sys.exit(1)

    if not get_api_key():
        print(f"환경변수 {API_ENV}가 없어 시험용 키(sample, 5건)로 조회해요.")
    libs = fetch_libraries(gu)
    print(f"{gu} 공공도서관 {len(libs)}곳")
    for i, lib in enumerate(libs, 1):
        print(f"{i:2d}. {lib['name']} ({lib['kind']})\n    주소: {lib['addr']}\n"
              f"    전화: {lib['tel']}  운영: {lib['op_time']}  휴관: {lib['closed']}\n"
              f"    API 좌표: {lib['api_lat']}, {lib['api_lng']}")
