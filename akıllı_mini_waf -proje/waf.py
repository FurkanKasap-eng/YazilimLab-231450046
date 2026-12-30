# waf.py
# WAF'in beyni burasi. Gelen yaziyi inceler, puan verir, gerekirse IP'yi banlar.

import re
import time
from urllib.parse import unquote_plus
from urllib.parse import parse_qsl, urlparse

import ml
# Panelden degistirilebilen ayarlar
ayarlar = {
    "acik": True,
    "esik": 5        # threshold: puan buna ulasirsa istek engellenir
}

# Sabit ayarlar
ISTEK_LIMITI = 30    # bir IP en fazla kac istek atabilir
ISTEK_SURESI = 10    # kac saniye icinde
CEZA_LIMITI = 5      # kac cezadan sonra ban yer
BAN_SURESI = 30      # ban kac saniye surer

# Saldiri kurallari. Her kuralin bir puani var.
kurallar = [
    {"tur": "SQL Injection", "ad": "Tek tırnak", "desen": r"'", "puan": 2},
    {"tur": "SQL Injection", "ad": "SQL yorum işareti", "desen": r"--", "puan": 2},
    {"tur": "SQL Injection", "ad": "OR 1=1 kalıbı", "desen": r"\b(or|and)\s+'?\w+'?\s*=\s*'?\w+", "puan": 5},
    {"tur": "SQL Injection", "ad": "UNION SELECT", "desen": r"union\s+(all\s+)?select", "puan": 6},
    {"tur": "SQL Injection", "ad": "Tablo silme, değiştirme", "desen": r";\s*(drop|delete|update|insert)\s", "puan": 6},
    {"tur": "XSS", "ad": "script etiketi", "desen": r"<\s*script", "puan": 6},
    {"tur": "XSS", "ad": "Olay kodu (onerror, onclick)", "desen": r"<.*\bon\w+\s*=", "puan": 6},
    {"tur": "XSS", "ad": "javascript: linki", "desen": r"javascript\s*:", "puan": 5},
    {"tur": "XSS", "ad": "alert komutu", "desen": r"alert\s*\(", "puan": 2}, {"ad": "Dizin atlama (../)", "desen": r"\.\./", "puan": 6, "tur": "Path Traversal"}
]

# IP adreslerini burada tutuyoruz (program kapaninca silinir)
istekler = {}    # ip -> istek zamanlari
cezalar = {}     # ip -> ceza sayisi
banlar = {}      # ip -> banin bitecegi zaman


def metni_temizle(metin):
    # Saldirgan yaziyi gizlemeye calisabilir, once duz hale getiriyoruz
    metin = unquote_plus(metin)                  # %27 -> '
    metin = metin.lower()                        # UNION -> union
    metin = re.sub(r"/\*.*?\*/", " ", metin)     # /* */ yorumlarini sil
    return metin


def puan_hesapla(metin):
    metin = metni_temizle(metin)
    toplam = 0
    tur = "Temiz"
    en_yuksek = 0
    bulunanlar = []

    for kural in kurallar:
        if re.search(kural["desen"], metin):
            toplam = toplam + kural["puan"]
            bulunanlar.append(kural)
            # Saldirinin turunu en yuksek puanli kural belirler
            if kural["puan"] > en_yuksek:
                en_yuksek = kural["puan"]
                tur = kural["tur"]
    # Kurallar yakalayamadiysa (5 puan alti) Random Forest'a soruyoruz
    if toplam < 5 and ml.saldiri_mi(metin):
        toplam, tur = ayarlar["esik"], "ML Tahmini"
    return toplam, tur, bulunanlar
def cok_istek_var_mi(ip):
    simdi = time.time()
    son_istekler = []

    # Sadece son 10 saniyedeki istekleri tut
    for zaman in istekler.get(ip, []):
        if simdi - zaman < ISTEK_SURESI:
            son_istekler.append(zaman)

    son_istekler.append(simdi)
    istekler[ip] = son_istekler

    if len(son_istekler) > ISTEK_LIMITI:
        return True
    return False


def ip_banla(ip):
    banlar[ip] = time.time() + BAN_SURESI
    cezalar[ip] = 0


def ip_banli_mi(ip):
    if ip in banlar and time.time() < banlar[ip]:
        return True
    return False


def ceza_ver(ip):
    cezalar[ip] = cezalar.get(ip, 0) + 1
    if cezalar[ip] >= CEZA_LIMITI:
        ip_banla(ip)


# Hocanin verdigi web sunucu kaydini acilista veri setine ekliyoruz
hoca = {"istek": 0, "saldirilar": []}


def hoca_veri_setini_yukle():
    with open("hoca_web_access.log", encoding="utf-8") as f:
        for satir in f:
            if '"' not in satir:
                continue
            hoca["istek"] = hoca["istek"] + 1
            adres = satir.split('"')[1].split(" ")[1]
            # adresteki ? isaretinden sonraki degerler (%27 gibi kodlar cozulur)
            for ad, deger in parse_qsl(urlparse(adres).query):
                toplam, tur, bulunanlar = puan_hesapla(deger)
                if sum(k["puan"] for k in bulunanlar) >= 5:    # dosyada etiket yok, kurallar etiketliyor
                    ml.saldiri.append(deger)
                    hoca["saldirilar"].append({"veri": deger, "tur": tur})
                else:
                    ml.normal.append(deger)
    ml.egit()


hoca_veri_setini_yukle()
