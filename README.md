# 서울, 부산, 경남, 경북 도서관 지도

멀티미디어 프로그래밍 기법 13주차 실습. 공공데이터 Open API로 도서관 주소를 받아 위도와 경도로 변환하고 지도에 표시한다.

배포 주소: https://legoschool-library-map.streamlit.app

| 파일 | 하는 일 |
|---|---|
| `streamlit_app.py` | 네 지역 지도를 한 사이트로 묶는 시작 파일 |
| `address_to_latlng.py` | 주소를 입력하면 위도와 경도를 알려 주는 단독 프로그램 |
| `geocoder.py` | 주소를 위도와 경도로 변환(카카오 로컬 API 또는 geopy Nominatim) |
| `library_api.py` | 공공데이터포털 부산광역시 도서관 정보 API 조회 |
| `seoul_library_api.py` | 서울 열린데이터광장 공공도서관 현황정보 API 조회 |
| `library_map_app.py` | 부산 도서관 지도 화면 |
| `seoul_library_map_app.py` | 서울 도서관 지도 화면 |
| `korea_library_api.py` | 전국도서관표준데이터 API로 경남·경북 도서관 조회(CSV 파일도 읽음) |
| `province_library_map_app.py` | 경남·경북 도서관 지도 화면 |

```powershell
pip install -r requirements.txt
streamlit run streamlit_app.py
```

인증키는 환경변수(또는 Streamlit Cloud의 Secrets) `seoul_libary_APIKEY`, `datagokr_libary_APIKEY`(경남·경북), `DATA_GO_KR_BUSAN_LIB_API`, `KAKAO_REST_API_KEY`로 넣는다. 키가 없으면 서울은 시험용 키로 강남구 5곳, 부산은 예시 자료 1곳으로 동작한다.
