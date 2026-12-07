"""
geocoder.py : 주소를 위도와 경도로 바꾸는 프로그램

- 카카오 로컬 API 키(환경변수 KAKAO_REST_API_KEY)가 있으면 카카오로 변환한다.
  카카오는 건물 번호(번길, 상세 주소)까지 찾아 준다.
- 키가 없으면 geopy 패키지의 Nominatim(OpenStreetMap)으로 변환한다.
  Nominatim은 무료지만 건물까지 못 찾는 경우가 많아서,
  못 찾으면 도로명 -> 동 -> 구 순서로 범위를 넓혀 다시 찾는다.

단독 시험:
    python geocoder.py
    python geocoder.py "강서구 명지오션시티10로 80(명지동)"
"""

import os
import re
import sys
import time

import requests

KAKAO_ENV = "KAKAO_REST_API_KEY"
KAKAO_URL = "https://dapi.kakao.com/v2/local/search/address.json"
KAKAO_KEYWORD_URL = "https://dapi.kakao.com/v2/local/search/keyword.json"

# 한 번 변환한 주소는 다시 묻지 않도록 저장해 둔다.
_cache = {}
# Nominatim 이용 규칙: 1초에 한 번까지만 요청한다.
_last_nominatim_call = 0.0
# Nominatim이 요청을 거절하면 이 시각까지 쉰다.
_nominatim_paused_until = 0.0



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

def get_kakao_key():
    """카카오 REST API 키를 읽는다(환경변수 -> secrets.toml). 없으면 빈 문자열."""
    return _read_secret(KAKAO_ENV)


# 주소 앞에 이미 시·도 이름이 있으면 city를 붙이지 않는다.
SIDO_PREFIX = ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종",
               "경기", "강원", "충청", "충북", "충남", "전라", "전북", "전남",
               "경상", "경북", "경남", "제주")


def clean_address(address, city="부산광역시"):
    """API 주소를 지도 검색에 맞게 다듬는다.

    예) "강서구 명지오션시티10로 80(명지동)" -> "부산광역시 강서구 명지오션시티10로 80"
        "서울특별시 강남구 테헤란로8길 36. 4층" -> "서울특별시 강남구 테헤란로8길 36"
    """
    addr = re.sub(r"\(.*?\)", "", address or "")       # 괄호 안 동 이름 제거
    # 도로명과 건물 번호 뒤의 건물 이름, 층 정보는 잘라 낸다.
    # 예) "학동로43길 17 논현2동주민센터 6층" -> "학동로43길 17"
    road_numbers = list(re.finditer(r"(로|길)\s*\d+(-\d+)?", addr))
    if road_numbers:
        addr = addr[:road_numbers[-1].end()]
    addr = re.sub(r"\s+", " ", addr).strip(" .,")
    if city and not addr.startswith(SIDO_PREFIX):
        addr = f"{city} {addr}"
    return addr


def _dong_in_parentheses(address):
    """괄호 안의 동 이름을 꺼낸다. 예) "(명지동)" -> "명지동" """
    m = re.search(r"\(([^)]*?동)[,)\s]", (address or "") + " ")
    return m.group(1) if m else ""


def geocode_kakao(address, key, city="부산광역시"):
    """카카오 로컬 API로 주소를 좌표로 바꾼다. 못 찾으면 None."""
    headers = {"Authorization": f"KakaoAK {key}"}
    query = clean_address(address, city)
    # 1) 주소 검색
    r = requests.get(KAKAO_URL, headers=headers, params={"query": query}, timeout=10)
    r.raise_for_status()
    docs = r.json().get("documents", [])
    # 2) 주소로 못 찾으면 키워드 검색(건물 이름 등)으로 한 번 더
    if not docs:
        r = requests.get(KAKAO_KEYWORD_URL, headers=headers, params={"query": query}, timeout=10)
        r.raise_for_status()
        docs = r.json().get("documents", [])
    if not docs:
        return None
    d = docs[0]
    return {
        "lat": float(d["y"]),   # 카카오는 y가 위도, x가 경도
        "lng": float(d["x"]),
        "source": "카카오",
        "level": "건물",
        "query": query,
    }


def _nominatim_candidates(address, city="부산광역시"):
    """Nominatim에 차례로 물어볼 주소 후보를 만든다(좁은 범위 -> 넓은 범위)."""
    full = clean_address(address, city)
    parts = full.split()
    cands = [(full, "건물")]
    # 끝의 건물 번호(예: 80, 80-1)를 뺀 도로명
    if len(parts) >= 3 and re.fullmatch(r"[\d\-]+", parts[-1]):
        cands.append((" ".join(parts[:-1]), "도로"))
    dong = _dong_in_parentheses(address)
    if dong and len(parts) >= 2:
        cands.append((f"{parts[0]} {parts[1]} {dong}", "동"))
    if len(parts) >= 2:
        cands.append((f"{parts[0]} {parts[1]}", "구"))
    return cands


def geocode_nominatim(address, city="부산광역시"):
    """geopy Nominatim으로 주소를 좌표로 바꾼다. 못 찾으면 None.

    Nominatim이 요청을 거절하면(요청이 많을 때 상태 코드 429, 629 등)
    10분 동안 Nominatim을 쓰지 않고 None을 돌려준다. 프로그램은 멈추지 않는다.
    """
    global _last_nominatim_call, _nominatim_paused_until
    from geopy.exc import GeopyError
    from geopy.geocoders import Nominatim

    if time.time() < _nominatim_paused_until:
        return None
    geolocator = Nominatim(user_agent="busan-library-map-class-practice")
    for query, level in _nominatim_candidates(address, city):
        wait = 1.0 - (time.time() - _last_nominatim_call)
        if wait > 0:
            time.sleep(wait)
        _last_nominatim_call = time.time()
        try:
            loc = geolocator.geocode(query, country_codes="kr", timeout=10)
        except GeopyError as e:
            print(f"[Nominatim 오류] {e} -> 10분 동안 Nominatim을 쉬어요.", file=sys.stderr)
            _nominatim_paused_until = time.time() + 600
            return None
        if loc:
            return {
                "lat": loc.latitude,
                "lng": loc.longitude,
                "source": "Nominatim",
                "level": level,
                "query": query,
            }
    return None


def address_to_latlng(address, kakao_key=None, city="부산광역시"):
    """주소 하나를 위도·경도로 바꾼다.

    city: 주소에 시·도 이름이 없을 때 앞에 붙일 이름(부산 API 주소는 "강서구 ..."로 시작)

    돌려주는 값: {"lat", "lng", "source", "level", "query"} 또는 None(못 찾음)
    level: 건물 / 도로 / 동 / 구 (어디까지 정확히 찾았는지)
    """
    if not address:
        return None
    if (city, address) in _cache:
        return _cache[(city, address)]

    key = kakao_key if kakao_key is not None else get_kakao_key()
    result = None
    if key:
        try:
            result = geocode_kakao(address, key, city)
        except requests.RequestException as e:
            print(f"[카카오 오류] {e} -> Nominatim으로 다시 찾습니다.", file=sys.stderr)
    if result is None:
        result = geocode_nominatim(address, city)

    if result is not None:   # 못 찾은 결과는 저장하지 않아 다음에 다시 찾는다
        _cache[(city, address)] = result
    return result


# ---------------------------------------------------------------
# 단독 시험: python geocoder.py ["주소"]
# ---------------------------------------------------------------
if __name__ == "__main__":
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    tests = sys.argv[1:] or [
        "강서구 명지오션시티10로 80(명지동)",   # 공공데이터포털 명세의 예시 주소
        "부산광역시 해운대구 해운대해변로 264",
        "서울특별시 강남구 테헤란로8길 36. 4층",   # 서울 API 주소(층 정보 포함)
    ]
    print("변환 방식:", "카카오 로컬 API" if get_kakao_key() else "geopy Nominatim (카카오 키 없음)")
    for addr in tests:
        r = address_to_latlng(addr)
        if r:
            print(f"- {addr}\n  -> 위도 {r['lat']:.6f}, 경도 {r['lng']:.6f}"
                  f"  [{r['source']}, {r['level']} 단위, 검색어: {r['query']}]")
        else:
            print(f"- {addr}\n  -> 좌표를 찾지 못했어요.")
