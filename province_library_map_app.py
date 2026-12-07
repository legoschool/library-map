"""
province_library_map_app.py : 경상남도·경상북도 도서관 위치를 지도에 표시하는 Streamlit 화면

- korea_library_api.py : 전국도서관표준데이터에서 시도별 도서관 주소를 가져온다.
- geocoder.py          : 주소를 위도·경도로 바꾼다.
- 지도와 거리 계산은 seoul_library_map_app.py의 함수를 함께 쓴다.

streamlit_app.py에서 make_page("경상남도"), make_page("경상북도")로 화면을 만든다.
단독 실행:
    streamlit run province_library_map_app.py
"""

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import geocoder
import korea_library_api as api
from seoul_library_map_app import distance_m, make_map

BASIS_GEOCODER = "주소 변환 좌표"
BASIS_API = "API 제공 좌표"
SHORT = {"경상남도": "경남", "경상북도": "경북"}


@st.cache_data(ttl=3600, show_spinner=False)
def get_province_libraries(sido):
    """한 시도의 도서관 전체 목록(1시간 동안 다시 요청하지 않음)."""
    return api.fetch_libraries(sido)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _cached_latlng(address, sido):
    """찾은 좌표만 하루 동안 저장한다. 못 찾으면 예외를 내서 저장하지 않는다."""
    pos = geocoder.address_to_latlng(address, city=sido)
    if pos is None:
        raise LookupError(address)
    return pos


def get_latlng(address, sido):
    try:
        return _cached_latlng(address, sido)
    except LookupError:
        return None


def add_coordinates(libraries, basis, sido):
    """도서관마다 지도에 찍을 좌표를 정한다. 주소 변환을 못 하면 API 좌표를 쓴다."""
    rows = []
    bar = st.progress(0.0, text="주소를 좌표로 변환하는 중이에요.") if basis == BASIS_GEOCODER else None
    for i, lib in enumerate(libraries, 1):
        row = {**lib, "lat": lib["api_lat"], "lng": lib["api_lng"],
               "level": "", "source": "API", "gap": None}
        if basis == BASIS_GEOCODER:
            pos = get_latlng(lib["addr"], sido)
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


def render(sido):
    """한 시도의 도서관 지도 화면을 그린다."""
    short = SHORT.get(sido, sido)
    key = f"result_{short}"
    st.title(f"{short} 도서관 지도")

    # 왼쪽 설정 화면
    st.sidebar.header("조회 설정")
    sigungu = st.sidebar.selectbox("시군 선택", api.SIGUNGU[sido], key=f"sigungu_{short}")
    # 도서관이 많은 시(창원 83곳)는 주소 변환에 몇 분이 걸려서 API 좌표를 기본으로 둔다.
    basis = st.sidebar.radio("좌표 기준", [BASIS_GEOCODER, BASIS_API], index=1, key=f"basis_{short}")
    clicked = st.sidebar.button("도서관 조회", type="primary", use_container_width=True, key=f"btn_{short}")
    st.sidebar.divider()
    st.sidebar.caption("API 연동 상태")
    source = "연동됨" if api.get_api_key() else ("CSV 파일 사용" if api.has_csv() else "인증키 없음")
    st.sidebar.write(f"- 전국도서관표준데이터: {source}")
    st.sidebar.write(f"- 카카오 로컬 API: {'연동됨' if geocoder.get_kakao_key() else '미사용 (Nominatim 사용)'}")

    if clicked:
        try:
            with st.spinner(f"{sido} 도서관 목록을 가져오는 중이에요."):
                libraries = [lib for lib in get_province_libraries(sido)
                             if lib["area"].startswith(sigungu) or sigungu in lib["addr"].split()[:3]]
        except Exception as e:
            st.error(f"도서관 목록을 가져오지 못했어요. {e}")
            return
        st.session_state[key] = (sigungu, basis, add_coordinates(libraries, basis, sido) if libraries else [])

    if key not in st.session_state:
        st.info("왼쪽에서 시군을 선택하고 ‘도서관 조회’를 눌러 주세요.")
        return

    shown, shown_basis, rows = st.session_state[key]
    if not rows:
        st.warning(f"{shown}에서 찾은 도서관이 없어요.")
        return

    found = sum(r["lat"] is not None for r in rows)
    st.subheader(f"{shown} 도서관 위치 지도")
    st.caption(f"도서관 {len(rows)}곳 중 {found}곳 표시 ({shown_basis})")
    fallback = sum(r["source"] == "API(대체)" for r in rows)
    if fallback:
        st.warning(f"주소 변환 서비스가 응답하지 않아 {fallback}곳은 API 제공 좌표로 표시했어요. 10분 뒤 다시 조회해 주세요.")
    st_folium(make_map(rows), height=520, use_container_width=True, returned_objects=[], key=f"map_{short}")

    st.subheader(f"{shown} 도서관 상세 현황")
    table = pd.DataFrame(rows).rename(columns={
        "area": "시군구", "name": "도서관명", "kind": "구분", "addr": "주소", "tel": "전화번호",
        "op_time": "운영시간", "closed": "휴관일", "homepage": "홈페이지",
        "lat": "위도", "lng": "경도", "level": "좌표 정확도", "source": "좌표 출처",
        "gap": "API 좌표와 차이(m)"})
    columns = ["시군구", "도서관명", "구분", "주소", "전화번호", "운영시간", "휴관일", "홈페이지", "위도", "경도"]
    if shown_basis == BASIS_GEOCODER:
        columns += ["좌표 정확도", "좌표 출처", "API 좌표와 차이(m)"]
    st.dataframe(table[columns], hide_index=True, use_container_width=True,
                 column_config={"홈페이지": st.column_config.LinkColumn("홈페이지")})


def make_page(sido):
    """st.navigation에 넣을 화면 함수를 만든다."""
    def page():
        render(sido)
    page.__name__ = f"page_{SHORT.get(sido, sido)}"
    return page


if __name__ == "__main__":
    st.set_page_config(page_title="경남·경북 도서관 지도", layout="wide")
    render("경상남도")
