"""Müşteri avı listesini günceller.

- R10.net "Yazılım & Kodlama İş Verenler" ilanları: her çalıştırmada.
- OpenStreetMap'te web sitesi kayıtlı olmayan işletmeler: haftada bir (Pazartesi)
  ya da veri dosyası yoksa / --osm verilirse.

Bir kaynak hata verirse eski veri korunur; site hiçbir zaman boş kalmaz.
Yalnızca standart kütüphane kullanır.
"""
import datetime as dt
import html
import json
import math
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
OSM_UA = "musteri-avi-lead-list/1.0 (+https://github.com/osmnnuri/musteri-avi)"
TODAY = dt.date.today().isoformat()

R10_URL = "https://www.r10.net/yazilim-kodlama-is-verenler/"
# Başlıkta bunlardan biri geçen ilanlar alınır, ikinci listedekiler elenir.
JOB_KEEP = re.compile(r"site|web|html|landing|sayfa|tasar|flutter|mobil|uygulama|android|ios|app|webmaster|e.?ticaret|panel", re.I)
JOB_DROP = re.compile(r"wordpress|shopify|opencart|ideasoft|ticimax|joomla|bot|oyun animasyon", re.I)
CLOSED = re.compile(r"^\s*([iİI][şs] verildi|verilmi[şs]tir|kapand[ıi]|bulundu)", re.I)
JOB_FIT = re.compile(r"html|landing|flutter|yay[ıi]n|kurumsal|tek sayfa|ö[ğg]renci|mobil uyumlu", re.I)

OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
CAT_TR = {
    "hairdresser": "Kuaför", "beauty": "Güzellik", "car_repair": "Oto tamir", "tyres": "Lastikçi",
    "optician": "Optik", "florist": "Çiçekçi", "bakery": "Fırın", "butcher": "Kasap",
    "furniture": "Mobilya", "hardware": "Hırdavat", "restaurant": "Restoran", "cafe": "Kafe",
    "dentist": "Diş", "clinic": "Klinik", "veterinary": "Veteriner", "fast_food": "Fast food",
    "car_wash": "Oto yıkama", "driving_school": "Sürücü kursu",
}
OSM_QUERY = """[out:json][timeout:240];
area["ISO3166-1"="TR"][admin_level=2]->.tr;
(
 nwr(area.tr)["shop"~"^(hairdresser|beauty|car_repair|tyres|optician|florist|bakery|butcher|furniture|hardware)$"]["phone"][!"website"][!"contact:website"]["name"];
 nwr(area.tr)["amenity"~"^(restaurant|cafe|dentist|clinic|veterinary|fast_food|car_wash|driving_school)$"]["phone"][!"website"][!"contact:website"]["name"];
 nwr(area.tr)["craft"]["phone"][!"website"][!"contact:website"]["name"];
);
out center tags;"""
PROV_QUERY = """[out:json][timeout:120];area["ISO3166-1"="TR"][admin_level=2]->.tr;
rel(area.tr)["admin_level"="4"]["boundary"="administrative"];out center tags;"""


def log(*a):
    print(*a, flush=True)


def get(url, ua=UA, data=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def load(name, default):
    p = DATA / name
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(name, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def clean(s):
    s = unicodedata.normalize("NFC", html.unescape(s))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


# ---------------- R10 ilanları ----------------
def r10_page():
    """R10 bazen GitHub sunucularını 403 ile geri çeviriyor (bot koruması).
    Engeli aşmaya çalışmıyoruz: bir kez biraz bekleyip yeniden soruyoruz, olmazsa vazgeçiyoruz."""
    for attempt in range(2):
        try:
            return get(R10_URL)
        except urllib.error.HTTPError as e:
            if attempt == 0 and e.code in (403, 429, 500, 502, 503, 504):
                log(f"  R10 {e.code} döndü; 90 sn sonra bir kez daha denenecek")
                time.sleep(90)
                continue
            raise


def update_jobs():
    prev = load("jobs.json", {})
    old = {j["id"]: j for j in prev.get("items", [])}
    try:
        page = r10_page()
    except Exception as e:
        # Eski ilanlar yerinde kalsın; sayfa kullanıcıya ilanların hangi günden kaldığını söylesin.
        prev["r10_hata"] = {"tarih": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "mesaj": str(e)[:120]}
        save("jobs.json", prev)
        raise
    found = {}
    pat = r'href="(?:https://www\.r10\.net)?/?(yazilim-kodlama-is-verenler/(\d+)-[^"]+?)(?:-\d+)?\.html"[^>]*>(.*?)</a>'
    for m in re.finditer(pat, page, re.S):
        tid, title = m.group(2), clean(m.group(3))
        if tid in found or len(title) < 6 or title.startswith("Sonuncu") or "Kategori Kural" in title:
            continue
        if not JOB_KEEP.search(title) or JOB_DROP.search(title):
            continue
        found[tid] = {"id": tid, "title": title, "url": f"https://www.r10.net/{m.group(1)}.html"}
    if not found:
        raise RuntimeError("R10 sayfasında ilan bulunamadı (yapı değişmiş ya da erişim engellenmiş olabilir)")
    items = []
    for tid, j in found.items():
        if tid in old and old[tid].get("text"):
            j["text"], j["first_seen"] = old[tid]["text"], old[tid].get("first_seen", TODAY)
        else:
            try:
                t = get(j["url"])
                # İlk mesajın özeti sayfanın meta açıklamasında duruyor.
                m = re.search(r'<meta name="description" content="([^"]*)"', t)
                txt = clean(m.group(1)) if m else ""
                # İlan sahibinin telefonu herkese açık sayfada yayınlanmasın; ilana bağlantıdan ulaşılır.
                txt = re.sub(r"(\+?90[\s.-]?)?0?\s?5\d{2}[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}", "[telefon ilanda]", txt)
                j["text"] = txt[:280]
            except Exception as e:
                log("  ilan okunamadı", tid, e)
                j["text"] = ""
            j["first_seen"] = old.get(tid, {}).get("first_seen", TODAY if old else "")
            time.sleep(1.5)  # siteye yük bindirmemek için
        if CLOSED.search(unicodedata.normalize("NFC", j["text"])):
            continue  # iş verilmiş, listede tutma
        j["fit"] = bool(JOB_FIT.search(j["title"] + " " + j["text"]))
        items.append(j)
    items.sort(key=lambda j: int(j["id"]), reverse=True)
    save("jobs.json", {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "items": items})
    log(f"R10: {len(items)} ilan, {sum(1 for j in items if j['first_seen'] == TODAY)} yeni")


# ---------------- OSM işletmeleri ----------------
def overpass(q):
    body = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for attempt in range(6):
        for url in OVERPASS:
            try:
                txt = get(url, ua=OSM_UA, data=body, timeout=300)
                if txt.lstrip().startswith("{"):
                    return json.loads(txt)["elements"]
                last = txt[:120]
            except Exception as e:
                last = e
        wait = 30 * 2 ** attempt
        log(f"  Overpass meşgul ({last}); {wait} sn bekleniyor")
        time.sleep(min(wait, 300))
    raise RuntimeError(f"Overpass yanıt vermedi: {last}")


def update_businesses():
    prov = [(e["tags"]["name"], e["center"]["lat"], e["center"]["lon"])
            for e in overpass(PROV_QUERY) if "center" in e and "name" in e.get("tags", {})]
    if len(prov) < 70:
        raise RuntimeError(f"İl listesi eksik geldi ({len(prov)})")
    els = overpass(OSM_QUERY)
    if len(els) < 1000:
        raise RuntimeError(f"Çok az işletme geldi ({len(els)}); eski veri korunuyor")
    seen = {r[9]: r[11] for r in load("isletmeler.json", {}).get("items", []) if len(r) > 11}
    rows = []
    for e in els:
        t = e.get("tags", {})
        # Bir yer hem shop hem amenity taşıyabilir (ör. kafe + shop=coffee); sorguda eşleşeni al.
        k = next((v for v in (t.get("amenity"), t.get("shop")) if v in CAT_TR), t.get("shop") or t.get("amenity") or "")
        cat = f"Usta ({t['craft']})" if "craft" in t else CAT_TR.get(k, k)
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        if lat is None:
            continue
        social = t.get("contact:instagram") or t.get("contact:facebook") or t.get("facebook") or t.get("instagram") or ""
        city = (t.get("addr:province") or t.get("addr:city") or "").strip()
        canon = next((p[0] for p in prov if p[0].casefold() == city.casefold()), None)
        if city.casefold() in ("istanbul", "i̇stanbul"):
            canon = "İstanbul"
        approx = 0
        if not canon:
            canon = min(prov, key=lambda p: (p[1] - lat) ** 2 + ((p[2] - lon) * math.cos(math.radians(lat))) ** 2)[0]
            approx = 1
        district = t.get("addr:district") or (t.get("addr:city") if t.get("addr:province") else "") or ""
        addr = " ".join(x for x in (t.get("addr:street", ""), t.get("addr:housenumber", "")) if x)
        oid = f"{e['type']}/{e['id']}"
        rows.append([t["name"], cat, t.get("phone") or t.get("contact:phone") or "", canon, district, addr,
                     social, round(lat, 5), round(lon, 5), oid, approx, seen.get(oid, TODAY if seen else "")])
    rows.sort(key=lambda x: (x[6] == "", x[3], x[1], x[0]))
    save("isletmeler.json", {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "items": rows})
    log(f"OSM: {len(rows)} işletme, {sum(1 for r in rows if r[11] == TODAY)} yeni")


def main():
    errors = []
    try:
        update_jobs()
    except Exception as e:
        errors.append(f"R10: {e}")
        # GitHub'da sarı uyarı olarak görünür, e-posta göndermez.
        print(f"::warning title=R10 erişilemedi::{e}. Eski ilanlar korunuyor.", flush=True)
    want_osm = "--osm" in sys.argv or dt.date.today().weekday() == 0 or not (DATA / "isletmeler.json").exists()
    if want_osm:
        try:
            update_businesses()
        except Exception as e:
            errors.append(f"OSM: {e}")
    for e in errors:
        log("HATA:", e)
    # Tek günlük kesinti için e-posta gönderme: eski veri yerinde ve sayfa durumu gösteriyor.
    # Yalnızca veri gerçekten bayatladıysa (ilanlar 3, işletmeler 14 günden eski) iş kırmızı yansın.
    stale = []
    for name, days in (("jobs.json", 3), ("isletmeler.json", 14)):
        upd = load(name, {}).get("updated")
        try:
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(upd)
        except Exception:
            age = dt.timedelta(days=999)
        if age > dt.timedelta(days=days):
            stale.append(f"{name} {age.days} gündür güncellenemedi")
    for s_ in stale:
        log("BAYAT:", s_)
    if stale:
        sys.exit(1)


if __name__ == "__main__":
    main()
