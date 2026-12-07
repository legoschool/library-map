"""
address_to_latlng.py : 주소를 입력하면 위도와 경도를 알려 주는 프로그램

PyCharm에서 이 파일을 열고 실행(Shift+F10)한 뒤, 아래 실행 창에 주소를 입력한다.
빈 줄을 입력하면 끝난다.

필요한 패키지: pip install geopy
"""

import re
import time

from geopy.geocoders import Nominatim

geolocator = Nominatim(user_agent="address_to_latlng_class_practice")


def clean(address):
    """괄호 안 글자와 '3층' 같은 뒷부분을 지워서 찾기 쉽게 만든다."""
    address = re.sub(r"\(.*?\)", "", address).strip()
    match = list(re.finditer(r"(로|길)\s*\d+(-\d+)?", address))
    if match:
        address = address[:match[-1].end()]
    return address


def address_to_latlng(address):
    """주소를 (위도, 경도, 찾은 주소)로 바꾼다. 못 찾으면 None."""
    words = clean(address).split()
    # 전체 주소로 못 찾으면 뒤에서부터 한 낱말씩 줄여 가며 다시 찾는다.
    for n in range(len(words), 1, -1):
        query = " ".join(words[:n])
        location = geolocator.geocode(query, country_codes="kr", timeout=10)
        time.sleep(1)  # Nominatim은 1초에 한 번까지만 요청할 수 있다.
        if location:
            return location.latitude, location.longitude, query
    return None


if __name__ == "__main__":
    print("주소를 입력하면 위도와 경도를 알려 줍니다. (끝내려면 그냥 Enter)")
    while True:
        address = input("\n주소: ").strip()
        if not address:
            break
        result = address_to_latlng(address)
        if result:
            lat, lng, used = result
            print(f"  위도: {lat:.6f}")
            print(f"  경도: {lng:.6f}")
            if used != address:
                print(f"  (찾은 주소: {used})")
        else:
            print("  좌표를 찾지 못했어요. 시나 구 이름을 넣어 다시 입력해 주세요.")
