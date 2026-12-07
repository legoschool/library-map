"""
library_api.py : 부산광역시 도서관 정보 Open API에서 도서관 목록을 가져오는 프로그램

- 공공데이터포털 「부산광역시_도서관 정보」(BusanLibraryInfoService/getLibraryInfo)
- 인증키는 환경변수 DATA_GO_KR_BUSAN_LIB_API 에서 읽는다.
- 요청 변수: serviceKey, pageNo, numOfRows, resultType=json, library_area(구 이름)
- 응답 항목: library_area(지역), library_nm(도서관명), library_addr(주소),
             library_tel(전화번호), library_hompage(홈페이지, 철자 그대로)

단독 시험:
    python library_api.py 강서구            # Open API로 조회(인증키 필요)
    python library_api.py 강서구 --sample   # 인증키 없이 예시 자료로 조회
"""

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

import requests

API_URL = "https://apis.data.go.kr/6260000/BusanLibraryInfoService/getLibraryInfo"
API_ENV = "DATA_GO_KR_BUSAN_LIB_API"
SAMPLE_FILE = Path(__file__).with_name("sample_libraries.json")

# 부산광역시의 구·군 16곳 (펼침 메뉴에 쓴다)
BUSAN_GU = [
    "중구", "서구", "동구", "영도구", "부산진구", "동래구", "남구", "북구",
    "해운대구", "사하구", "금정구", "강서구", "연제구", "수영구", "사상구", "기장군",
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
    """환경변수에서 인증키를 읽는다.
    포털의 '인코딩' 키(%2B 등)를 넣어도 되도록 한 번 풀어서 쓴다."""
    key = _read_secret(API_ENV)
    return unquote(key) if "%" in key else key


def _to_library(raw):
    """API 항목 하나를 프로그램에서 쓰는 모양으로 바꾼다."""
    return {
        "area": (raw.get("library_area") or "").strip(),
        "name": (raw.get("library_nm") or "").strip(),
        "addr": (raw.get("library_addr") or "").strip(),
        "tel": (raw.get("library_tel") or "").strip(),
        "homepage": (raw.get("library_hompage") or raw.get("library_homepage") or "").strip(),
    }


def _find_items(data):
    """JSON 안 어디에 있든 도서관 항목(library_nm이 있는 dict)을 모두 찾는다.
    응답의 감싸는 구조(response/body/items/item 등)가 바뀌어도 동작하게 한다."""
    if isinstance(data, dict):
        if "library_nm" in data:
            return [data]
        found = []
        for v in data.values():
            found += _find_items(v)
        return found
    if isinstance(data, list):
        found = []
        for v in data:
            found += _find_items(v)
        return found
    return []


def _find_value(data, key):
    """JSON 안에서 key에 해당하는 첫 값을 찾는다(totalCount, resultCode 등)."""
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
    """API 응답 글(JSON 또는 XML)을 읽어 (항목 목록, 전체 개수)를 돌려준다.
    오류 응답이면 RuntimeError를 낸다."""
    try:
        data = json.loads(text)
    except ValueError:
        # 인증키 오류 등은 resultType=json이어도 XML로 온다.
        root = ET.fromstring(text)
        msg = root.findtext(".//returnAuthMsg") or root.findtext(".//errMsg")
        code = root.findtext(".//resultCode")
        if msg or (code and code not in ("00", "0")):
            raise RuntimeError(f"API 오류: {msg or root.findtext('.//resultMsg')}")
        items = [{c.tag: (c.text or "") for c in it} for it in root.iter("item")]
        total = int(root.findtext(".//totalCount") or len(items))
        return [_to_library(i) for i in items], total

    # 인증키 오류 응답 예: {"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"errMsg": ...}}}
    err = _find_value(data, "returnAuthMsg") or _find_value(data, "errMsg")
    if err:
        raise RuntimeError(f"API 오류: {err} ({_find_value(data, 'errMsg')})")
    code = _find_value(data, "resultCode") or _find_value(data, "code")
    if code is not None and str(code) not in ("00", "0"):
        msg = _find_value(data, "resultMsg") or _find_value(data, "message")
        raise RuntimeError(f"API 오류({code}): {msg}")
    items = [_to_library(i) for i in _find_items(data)]
    total = int(_find_value(data, "totalCount") or len(items))
    return items, total


def _filter_gu(libraries, gu):
    """선택한 구의 도서관만 남긴다(지역 값이나 주소에 구 이름이 있으면 포함)."""
    if not gu:
        return libraries
    return [lib for lib in libraries if gu in lib["area"] or lib["addr"].startswith(gu)]


def fetch_libraries(gu=None, api_key=None, rows=100):
    """Open API로 도서관 목록을 가져온다. gu를 주면 그 구의 도서관만 가져온다.

    돌려주는 값: [{"area", "name", "addr", "tel", "homepage"}, ...]
    """
    key = api_key or get_api_key()
    if not key:
        raise ValueError(f"인증키가 없어요. 환경변수 {API_ENV}를 등록해 주세요.")

    libraries, page = [], 1
    while True:
        params = {"serviceKey": key, "pageNo": page, "numOfRows": rows, "resultType": "json"}
        if gu:
            params["library_area"] = gu
        r = requests.get(API_URL, params=params, timeout=15)
        try:
            items, total = parse_response(r.text)   # 오류 응답이면 여기서 이유를 알려 준다
        except (ValueError, ET.ParseError):
            r.raise_for_status()                    # 응답을 못 읽으면 HTTP 상태로 알린다
            raise
        libraries += items
        # 다 받았거나 더 받을 것이 없으면 그만
        if not items or len(libraries) >= total:
            break
        page += 1
    return _filter_gu(libraries, gu)


def load_sample(gu=None):
    """인증키 없이 시험할 때 쓰는 예시 자료(sample_libraries.json)를 읽는다.
    실제 응답과 같은 parse_response()를 거치므로 읽는 코드도 함께 시험된다."""
    items, _ = parse_response(SAMPLE_FILE.read_text(encoding="utf-8"))
    return _filter_gu(items, gu)


# ---------------------------------------------------------------
# 단독 시험: python library_api.py [구 이름] [--sample]
# ---------------------------------------------------------------
if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    use_sample = "--sample" in sys.argv
    gu = args[0] if args else "강서구"
    if gu not in BUSAN_GU:
        print(f"'{gu}'는 부산의 구·군이 아니에요. 가능한 값: {', '.join(BUSAN_GU)}")
        sys.exit(1)

    if use_sample or not get_api_key():
        if not use_sample:
            print(f"환경변수 {API_ENV}가 없어 예시 자료로 조회해요.")
        libs = load_sample(gu)
        print(f"[예시 자료] {gu} 도서관 {len(libs)}곳")
    else:
        libs = fetch_libraries(gu)
        print(f"[Open API] {gu} 도서관 {len(libs)}곳")

    for i, lib in enumerate(libs, 1):
        print(f"{i:2d}. {lib['name']}\n    주소: {lib['addr']}\n    전화: {lib['tel']}  홈페이지: {lib['homepage']}")
