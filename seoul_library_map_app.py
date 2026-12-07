"""
seoul_library_map_app.py : 선택한 서울 자치구의 공공도서관 위치를 지도에 표시하는 Streamlit 앱

- seoul_library_api.py : 서울 열린데이터광장 Open API로 도서관 주소를 가져온다.
- geocoder.py          : 주소를 위도·경도로 바꾼다(부산 버전과 같이 쓴다).
- 이 파일               : 두 모듈을 불러 지도(folium)와 표로 보여 준다.

서울 API는 도서관 좌표(XCNTS, YDNTS)도 함께 준다.
그래서 geocoder.py로 바꾼 좌표가 API 좌표와 몇 m 차이 나는지 표에서 비교할 수 있다.

실행:
    streamlit run seoul_library_map_app.py
"""

import math

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import geocoder
import seoul_library_api as api

SEOUL_CENTER = (37.5665, 126.9780)   # 서울시청
CITY = "서울특별시"
BASIS_GEOCODER = "주소 변환 좌표"
BASIS_API = "API 제공 좌표"


@st.cache_data(ttl=3600, show_spinner=False)
def get_all_libraries():
    """서울 공공도서관 전체 목록(1시간 동안 다시 요청하지 않음)."""
    return api.fetch_all()


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _cached_latlng(address):
    """찾은 좌표만 하루 동안 저장한다. 못 찾으면 예외를 내서 저장하지 않는다."""
    pos = geocoder.address_to_latlng(address, city=CITY)
    if pos is None:
        raise LookupError(address)
    return pos


def get_latlng(address):
    """주소를 좌표로 바꾼다. 못 찾으면 None."""
    try:
        return _cached_latlng(address)
    except LookupError:
        return None


def distance_m(lat1, lng1, lat2, lng2):
    """두 좌표 사이의 거리(m). 하버사인 공식."""
    if None in (lat1, lng1, lat2, lng2):
        return None
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)))


def add_coordinates(libraries, basis):
    """도서관마다 지도에 찍을 좌표를 정한다.
    주소 변환 좌표를 고르면 geocoder.py로 바꾸고, 못 찾은 곳만 API 좌표를 쓴다."""
    rows = []
    bar = st.progress(0.0, text="주소를 좌표로 변환하는 중이에요.") if basis == BASIS_GEOCODER else None
    for i, lib in enumerate(libraries, 1):
        row = {**lib, "lat": lib["api_lat"], "lng": lib["api_lng"],
               "level": "", "source": "API", "gap": None}
        if basis == BASIS_GEOCODER:
            pos = get_latlng(lib["addr"])
            if pos:
                row.update(lat=pos["lat"], lng=pos["lng"], level=pos["level"], source=pos["source"],
                           gap=distance_m(pos["lat"], pos["lng"], lib["api_lat"], lib["api_lng"]))
            else:
                row.update(level="찾지 못함", source="API(대체)")
            bar.progress(i / len(libraries), text=f"좌표 변환 {i}/{len(libraries)}")
        rows.append(row)
    if bar:
        bar.empty()
    return rows


def make_map(rows):
    """좌표가 있는 도서관을 folium 지도에 표시한다."""
    points = [(r["lat"], r["lng"]) for r in rows if r["lat"] is not None]
    m = folium.Map(location=points[0] if points else SEOUL_CENTER, zoom_start=13)
    for r in rows:
        if r["lat"] is None:
            continue
        link = f'<br><a href="{r["homepage"]}" target="_blank">홈페이지 ↗</a>' if r["homepage"] else ""
        popup = (f'<b>{r["name"]}</b><br>{r["addr"]}<br>{r["tel"]}'
                 f'<br>운영: {r["op_time"]}<br>휴관: {r["closed"]}{link}')
        folium.Marker(
            location=(r["lat"], r["lng"]),
            popup=folium.Popup(popup, max_width=280),
            tooltip=r["name"],
            icon=folium.Icon(color="blue", icon="book", prefix="fa"),
        ).add_to(m)
    if len(points) > 1:
        m.fit_bounds(points)   # 모든 도서관이 한 화면에 들어오게 맞춤
    return m


def sidebar():
    """왼쪽 설정 화면: 구 선택, 좌표 기준, 조회 버튼, API 연동 상태."""
    st.sidebar.header("조회 설정")
    has_key = bool(api.get_api_key())
    gu = st.sidebar.selectbox("자치구 선택", api.SEOUL_GU, index=0)
    basis = st.sidebar.radio("좌표 기준", [BASIS_GEOCODER, BASIS_API])
    clicked = st.sidebar.button("도서관 조회", type="primary", use_container_width=True)

    st.sidebar.divider()
    st.sidebar.caption("API 연동 상태")
    st.sidebar.write(f"- 서울 열린데이터광장: {'연동됨' if has_key else '시험용 키 (강남구 5곳)'}")
    st.sidebar.write(f"- 카카오 로컬 API: {'연동됨' if geocoder.get_kakao_key() else '미사용 (Nominatim 사용)'}")
    return gu, basis, clicked


def main():
    st.set_page_config(page_title="서울 도서관 지도", layout="wide")
    st.title("서울 도서관 지도")

    gu, basis, clicked = sidebar()

    if clicked:
        try:
            with st.spinner("서울 공공도서관 목록을 가져오는 중이에요."):
                libraries = [lib for lib in get_all_libraries() if lib["area"] == gu]
        except Exception as e:
            st.error(f"도서관 목록을 가져오지 못했어요. {e}")
            return
        st.session_state["seoul_result"] = (gu, basis, add_coordinates(libraries, basis) if libraries else [])

    if "seoul_result" not in st.session_state:
        st.info("왼쪽에서 자치구를 선택하고 ‘도서관 조회’를 눌러 주세요.")
        return

    shown_gu, shown_basis, rows = st.session_state["seoul_result"]
    if not rows:
        st.warning(f"{shown_gu}에서 찾은 도서관이 없어요.")
        return

    found = sum(r["lat"] is not None for r in rows)
    st.subheader(f"{shown_gu} 도서관 위치 지도")
    st.caption(f"도서관 {len(rows)}곳 중 {found}곳 표시 ({shown_basis})")
    fallback = sum(r["source"] == "API(대체)" for r in rows)
    if fallback:
        st.warning(f"주소 변환 서비스가 응답하지 않아 {fallback}곳은 API 제공 좌표로 표시했어요. 10분 뒤 다시 조회해 주세요.")
    st_folium(make_map(rows), height=520, use_container_width=True, returned_objects=[])

    st.subheader(f"{shown_gu} 도서관 상세 현황")
    table = pd.DataFrame(rows).rename(columns={
        "name": "도서관명", "kind": "구분", "addr": "주소", "tel": "전화번호",
        "op_time": "운영시간", "closed": "휴관일", "homepage": "홈페이지",
        "lat": "위도", "lng": "경도", "level": "좌표 정확도", "source": "좌표 출처",
        "gap": "API 좌표와 차이(m)"})
    columns = ["도서관명", "구분", "주소", "전화번호", "운영시간", "휴관일", "홈페이지", "위도", "경도"]
    if shown_basis == BASIS_GEOCODER:
        columns += ["좌표 정확도", "좌표 출처", "API 좌표와 차이(m)"]
    st.dataframe(table[columns], hide_index=True, use_container_width=True,
                 column_config={"홈페이지": st.column_config.LinkColumn("홈페이지")})


if __name__ == "__main__":
    main()
