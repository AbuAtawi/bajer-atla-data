"""طقس المحافظات من MET Norway (api.met.no) → weather.json.

ليش هيچ: MET Norway مجاني حتى للتطبيقات اللي بيها إعلانات (CC BY 4.0)، بس
يطلب سيرفر وسيط بدل ما كل موبايل يتصل بيهم — فـ GitHub يجيب الطقس مرة كل
ساعتين لـ 18 محافظة، والتطبيق يقرا الملف.

شروطهم اللي ملتزمين بيها:
- User-Agent يعرّف التطبيق + طريقة تواصل.
- الإحداثيات 4 مراتب عشرية كحد أقصى.
- ما نعيد الطلب قبل وقت Expires، ونستعمل If-Modified-Since.
- ذكر المصدر: "MET Norway" (CC BY 4.0).
"""

import datetime as dt
import email.utils
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "weather.json"
META = ROOT / "state" / "weather_meta.json"
URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat:.4f}&lon={lon:.4f}"
USER_AGENT = "BajerAtla/2.0 (+https://github.com/AbuAtawi/bajer-atla-data)"
BAGHDAD = dt.timezone(dt.timedelta(hours=3))

PROVINCES = {
    "بغداد": (33.3152, 44.3661), "البصرة": (30.5085, 47.7804), "نينوى": (36.3350, 43.1189),
    "أربيل": (36.1911, 44.0092), "السليمانية": (35.5613, 45.4307), "دهوك": (36.8669, 42.9987),
    "كركوك": (35.4681, 44.3922), "الأنبار": (33.4250, 43.2990), "النجف": (32.0000, 44.3300),
    "كربلاء": (32.6160, 44.0249), "بابل": (32.4682, 44.5500), "ديالى": (33.7500, 44.6333),
    "واسط": (32.5000, 45.8200), "ميسان": (31.8400, 47.1500), "ذي قار": (31.0500, 46.2600),
    "المثنى": (31.3167, 45.2833), "صلاح الدين": (34.4500, 43.7500), "القادسية": (31.9900, 44.9300),
}


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def symbol(entry, key):
    block = entry.get("data", {}).get(key) or {}
    code = (block.get("summary") or {}).get("symbol_code", "")
    return code.split("_")[0] if code else ""


def summarize(payload):
    series = payload["properties"]["timeseries"]
    now_utc = dt.datetime.now(dt.timezone.utc)
    current = min(
        series,
        key=lambda e: abs(dt.datetime.fromisoformat(e["time"].replace("Z", "+00:00")) - now_utc),
    )
    tomorrow = (now_utc.astimezone(BAGHDAD) + dt.timedelta(days=1)).date()
    temps, noon_symbol = [], ""
    for entry in series:
        local = dt.datetime.fromisoformat(entry["time"].replace("Z", "+00:00")).astimezone(BAGHDAD)
        if local.date() != tomorrow:
            continue
        temps.append(entry["data"]["instant"]["details"]["air_temperature"])
        if local.hour in (11, 12, 13) and not noon_symbol:
            noon_symbol = symbol(entry, "next_6_hours") or symbol(entry, "next_1_hours")
    result = {
        "temp": round(current["data"]["instant"]["details"]["air_temperature"], 1),
        "symbol": symbol(current, "next_1_hours") or symbol(current, "next_6_hours"),
    }
    if temps:
        result["tomorrow"] = {"min": round(min(temps)), "max": round(max(temps)), "symbol": noon_symbol}
    return result


def main() -> int:
    meta = load(META, {})
    weather = load(OUT, {"provinces": {}})
    now = time.time()
    fetched = failed = 0
    for name, (lat, lon) in PROVINCES.items():
        info = meta.get(name, {})
        if info.get("expires", 0) > now:
            continue  # شرطهم: ما نطلب قبل Expires
        headers = {"User-Agent": USER_AGENT}
        if info.get("lastModified"):
            headers["If-Modified-Since"] = info["lastModified"]
        request = urllib.request.Request(URL.format(lat=lat, lon=lon), headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
                weather["provinces"][name] = summarize(payload)
                expires = response.headers.get("Expires")
                info = {
                    "expires": email.utils.parsedate_to_datetime(expires).timestamp() if expires else now + 1800,
                    "lastModified": response.headers.get("Last-Modified", ""),
                }
                fetched += 1
        except urllib.error.HTTPError as error:
            if error.code == 304:  # ما تغيّر شي
                info["expires"] = now + 1800
            else:
                failed += 1
                print(f"{name}: HTTP {error.code}")
        except Exception as error:  # noqa: BLE001
            failed += 1
            print(f"{name}: {error}")
        meta[name] = info
        time.sleep(0.2)  # أقل بهواية من 20 طلب بالثانية

    if fetched:
        weather["updatedAt"] = dt.datetime.now(BAGHDAD).isoformat(timespec="minutes")
        weather["source"] = "MET Norway"
        weather["license"] = "CC BY 4.0"
        OUT.write_text(json.dumps(weather, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    META.parent.mkdir(exist_ok=True)
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"weather: fetched {fetched}, failed {failed}")
    return 1 if failed == len(PROVINCES) else 0


if __name__ == "__main__":
    sys.exit(main())
