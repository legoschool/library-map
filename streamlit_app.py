"""
streamlit_app.py : 서울, 부산, 경남, 경북 도서관 지도를 한 사이트로 묶는 첫 파일

Streamlit Community Cloud에 배포할 때 이 파일을 시작 파일(Main file)로 지정한다.
왼쪽 메뉴에서 네 지역 지도를 고를 수 있다.

인증키는 Streamlit Cloud의 Secrets에 넣는다(최상위 값은 환경변수로도 읽힌다).
    seoul_libary_APIKEY = "..."
    datagokr_libary_APIKEY = "..."  # 경남·경북(전국도서관표준데이터)
    DATA_GO_KR_BUSAN_LIB_API = "..."
    KAKAO_REST_API_KEY = "..."      # 없어도 된다

실행:
    streamlit run streamlit_app.py
"""

import streamlit as st

import library_map_app
import province_library_map_app as province
import seoul_library_map_app

st.set_page_config(page_title="도서관 지도", layout="wide")
pages = st.navigation([
    st.Page(seoul_library_map_app.main, title="서울 도서관 지도", url_path="seoul", default=True),
    st.Page(library_map_app.main, title="부산 도서관 지도", url_path="busan"),
    st.Page(province.make_page("경상남도"), title="경남 도서관 지도", url_path="gyeongnam"),
    st.Page(province.make_page("경상북도"), title="경북 도서관 지도", url_path="gyeongbuk"),
])
pages.run()
