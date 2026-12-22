"""서울 25개 구 경계(GeoJSON)를 SVG 경로로 바꿔 src/admin/data/seoulMap.ts를 만든다.

원본: https://github.com/southkorea/seoul-maps (통계청 2013 행정구역 경계, simple 버전).
원본의 구 코드(11010...)는 통계청 코드라 이 프로젝트가 쓰는 법정동 코드(11110...)와 다르다.
그래서 구 이름으로 regionCodes.ts의 코드에 연결한다.

사용: python frontend/scripts/gen_seoul_map.py [원본.json]   (없으면 위 저장소에서 내려받음)
"""
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_URL = "https://raw.githubusercontent.com/southkorea/seoul-maps/master/kostat/2013/json/seoul_municipalities_geo_simple.json"
WIDTH = 600

geo = json.load(open(sys.argv[1], encoding="utf-8")) if len(sys.argv) > 1 else json.load(urllib.request.urlopen(SRC_URL))

region_ts = (ROOT / "src/admin/regionCodes.ts").read_text(encoding="utf-8")
seoul_block = region_ts.split("name: '서울특별시'")[1].split("code: '26000'")[0]
name_to_code = {n: c for c, n in re.findall(r"code: '(\d{5})', name: '([^']+)'", seoul_block)}
assert len(name_to_code) == 25, name_to_code


def rings(geometry):
    if geometry["type"] == "Polygon":
        return geometry["coordinates"]
    return [ring for poly in geometry["coordinates"] for ring in poly]


lat0 = 37.55
kx = math.cos(math.radians(lat0))
pts = [(lon * kx, -lat) for f in geo["features"] for r in rings(f["geometry"]) for lon, lat in r]
min_x, max_x = min(p[0] for p in pts), max(p[0] for p in pts)
min_y, max_y = min(p[1] for p in pts), max(p[1] for p in pts)
scale = WIDTH / (max_x - min_x)
height = round((max_y - min_y) * scale)


def proj(lon, lat):
    return ((lon * kx - min_x) * scale, (-lat - min_y) * scale)


def centroid(ring):
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    return (cx / (3 * a), cy / (3 * a)) if a else ring[0]


out = []
for f in geo["features"]:
    name = f["properties"]["name"]
    code = name_to_code[name]
    polys = f["geometry"]["coordinates"] if f["geometry"]["type"] == "MultiPolygon" else [f["geometry"]["coordinates"]]
    d = ""
    largest = None
    for poly in polys:
        for ring in poly:
            p = [proj(lon, lat) for lon, lat in ring]
            d += "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in p) + "Z"
        outer = [proj(lon, lat) for lon, lat in poly[0]]
        area = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(outer, outer[1:] + outer[:1])))
        if largest is None or area > largest[0]:
            largest = (area, outer)
    cx, cy = centroid(largest[1])
    out.append({"code": code, "name": name, "path": d, "cx": round(cx, 1), "cy": round(cy, 1)})

assert {o["code"] for o in out} == set(name_to_code.values())
out.sort(key=lambda o: o["code"])

dest = ROOT / "src/admin/data/seoulMap.ts"
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(
    "// 자동 생성 파일 - 직접 수정하지 말고 frontend/scripts/gen_seoul_map.py를 실행한다.\n"
    "// 원본: southkorea/seoul-maps (통계청 2013 행정구역 경계). 코드는 regionCodes.ts의 법정동 코드.\n"
    f"export const SEOUL_MAP_VIEWBOX = {{ width: {WIDTH}, height: {height} }}\n\n"
    "export interface SeoulDistrictShape {\n  code: string\n  name: string\n  path: string\n  cx: number\n  cy: number\n}\n\n"
    "export const SEOUL_DISTRICT_SHAPES: SeoulDistrictShape[] = "
    + json.dumps(out, ensure_ascii=False, indent=2)
    + "\n",
    encoding="utf-8",
)
print("wrote", dest, dest.stat().st_size, "bytes; height", height)
