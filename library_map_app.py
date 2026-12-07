"""
library_map_app.py : 선택한 구의 도서관 위치를 지도에 표시하는 Streamlit 앱

- library_api.py  : Open API로 도서관 주소를 가져온다.
- geocoder.py     : 주소를 위도·경도로 바꾼다.
- 이 파일          : 두 모듈을 불러 지도(folium)와 표로 보여 준다.

실행:
    streamlit run library_map_app.py
"""

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import geocoder
import library_api

BUSAN_CENTER = (35.1796, 129.0756)   # 부산시청 근처


@st.cache_data(ttl=3600, show_spinner=False)
def get_libraries(gu, use_sample):
    """도서관 목록을 가져온다(1시간 동안 같은 구는 다시 요청하지 않음)."""
    return library_api.load_sample(gu) if use_sample else library_api.fetch_libraries(gu)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _cached_latlng(address):
    """찾은 좌표만 하루 동안 저장한다. 못 찾으면 예외를 내서 저장하지 않는다."""
    pos = geocoder.address_to_latlng(address)
    if pos is None:
        raise LookupError(address)
    return pos


def get_latlng(address):
    """주소를 좌표로 바꾼다. 못 찾으면 None."""
    try:
        return _cached_latlng(address)
    except LookupError:
        return None


def add_coordinates(libraries):
    """도서관마다 좌표를 붙인다. 진행 막대로 진행 상황을 보여 준다."""
    bar = st.progress(0.0, text="주소를 좌표로 변환하는 중이에요.")
    rows = []
    for i, lib in enumerate(libraries, 1):
        pos = get_latlng(lib["addr"])
        rows.append({**lib,
                     "lat": pos["lat"] if pos else None,
                     "lng": pos["lng"] if pos else None,
                     "level": pos["level"] if pos else "찾지 못함",
                     "source": pos["source"] if pos else ""})
        bar.progress(i / len(libraries), text=f"좌표 변환 {i}/{len(libraries)}")
    bar.empty()
    return rows


def make_map(rows):
    """좌표가 있는 도서관을 folium 지도에 표시한다."""
    points = [(r["lat"], r["lng"]) for r in rows if r["lat"] is not None]
    m = folium.Map(location=points[0] if points else BUSAN_CENTER, zoom_start=13)
    for r in rows:
        if r["lat"] is None:
            continue
        link = f'<br><a href="{r["homepage"]}" target="_blank">홈페이지 ↗</a>' if r["homepage"] else ""
        popup = f'<b>{r["name"]}</b><br>{r["addr"]}<br>{r["tel"]}{link}'
        folium.Marker(
            location=(r["lat"], r["lng"]),
            popup=folium.Popup(popup, max_width=260),
            tooltip=r["name"],
            icon=folium.Icon(color="red", icon="book", prefix="fa"),
        ).add_to(m)
    if len(points) > 1:
        m.fit_bounds(points)   # 모든 도서관이 한 화면에 들어오게 맞춤
    return m


def sidebar():
    """왼쪽 설정 화면: 구 선택, 자료 출처, 조회 버튼, API 연동 상태."""
    st.sidebar.header("조회 설정")
    gu = st.sidebar.selectbox("구·군 선택", library_api.BUSAN_GU,
                              index=library_api.BUSAN_GU.index("강서구"))
    has_key = bool(library_api.get_api_key())
    use_sample = st.sidebar.checkbox("예시 자료 사용", value=not has_key,
                                     help="인증키가 없을 때 강서구 예시 1곳으로 동작을 확인해요.")
    clicked = st.sidebar.button("도서관 조회", type="primary", use_container_width=True)

    st.sidebar.divider()
    st.sidebar.caption("API 연동 상태")
    st.sidebar.write(f"- 부산시 도서관 API: {'연동됨' if has_key else '인증키 없음'}")
    st.sidebar.write(f"- 카카오 로컬 API: {'연동됨' if geocoder.get_kakao_key() else '미사용 (Nominatim 사용)'}")
    return gu, use_sample, clicked


def main():
    st.set_page_config(page_title="부산 도서관 지도", layout="wide")
    st.title("부산 도서관 지도")

    gu, use_sample, clicked = sidebar()

    if clicked:
        try:
            with st.spinner(f"{gu} 도서관 목록을 가져오는 중이에요."):
                libraries = get_libraries(gu, use_sample)
        except Exception as e:
            st.error(f"도서관 목록을 가져오지 못했어요. {e}")
            return
        st.session_state["result"] = (gu, add_coordinates(libraries) if libraries else [])

    if "result" not in st.session_state:
        st.info("왼쪽에서 구를 선택하고 ‘도서관 조회’를 눌러 주세요.")
        return

    shown_gu, rows = st.session_state["result"]
    if not rows:
        st.warning(f"{shown_gu}에서 찾은 도서관이 없어요.")
        return

    found = sum(r["lat"] is not None for r in rows)
    st.subheader(f"{shown_gu} 도서관 위치 지도")
    st.caption(f"도서관 {len(rows)}곳 중 {found}곳 표시")
    st_folium(make_map(rows), height=520, use_container_width=True, returned_objects=[])

    st.subheader(f"{shown_gu} 도서관 상세 현황")
    table = pd.DataFrame(rows).rename(columns={
        "name": "도서관명", "addr": "주소", "tel": "전화번호", "homepage": "홈페이지",
        "lat": "위도", "lng": "경도", "level": "좌표 정확도", "source": "변환 방식"})
    st.dataframe(
        table[["도서관명", "주소", "전화번호", "홈페이지", "위도", "경도", "좌표 정확도", "변환 방식"]],
        hide_index=True, use_container_width=True,
        column_config={"홈페이지": st.column_config.LinkColumn("홈페이지")},
    )


if __name__ == "__main__":
    main()
