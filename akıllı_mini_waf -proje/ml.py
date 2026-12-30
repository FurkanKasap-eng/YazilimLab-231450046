# ml.py
# Random Forest: kurallarin kacirdigi saldirilari tahmin eder.

import csv
import os
import threading
from urllib.parse import unquote

from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

print("Veri seti yukleniyor, model egitiliyor, biraz bekleyin...")

# Internetten alinan veri seti (github.com/Morzeux/HttpParamsDataset, MIT lisansi)
with open("payload_full.csv", encoding="utf-8") as f:
    satirlar = list(csv.DictReader(f))

yazilar = [s["payload"] for s in satirlar]
etiketler = [0 if s["label"] == "norm" else 1 for s in satirlar]    # 0 = normal, 1 = saldiri

turler = {}
for s in satirlar:
    turler[s["attack_type"]] = turler.get(s["attack_type"], 0) + 1

# Verinin %80'i egitim icin, %20'si test icin (model testtekileri hic gormez)
egitim, test, egitim_etiket, test_etiket = train_test_split(
    yazilar, etiketler, test_size=0.2, random_state=1, stratify=etiketler)

# Model yaziyi okuyamaz: 1-3 harflik parcalari sayilara ceviriyoruz (TF-IDF)
vektor = TfidfVectorizer(analyzer="char", ngram_range=(1, 3))
egitim_sayilari = vektor.fit_transform(egitim)

normal = [y for y, e in zip(egitim, egitim_etiket) if e == 0]
saldiri = [y for y, e in zip(egitim, egitim_etiket) if e == 1]
model = None

DOSYA = "ogrenilen.csv"    # siteden ogrendigi saldirilar burada saklanir
ogrenilenler = []
if os.path.exists(DOSYA):
    with open(DOSYA, encoding="utf-8", newline="") as f:
        for satir in csv.reader(f):
            ogrenilenler.append(satir[0])
            saldiri.append(satir[0])


def egit():
    global model
    yeni = RandomForestClassifier(n_estimators=100, random_state=1)
    n, s = list(normal), list(saldiri)    # egitim sirasinda liste degisirse sorun olmasin
    yeni.fit(vektor.transform(n + s), [0] * len(n) + [1] * len(s))
    model = yeni


egit()


# Yeni yakalanan saldiriyi kaydet, modeli arka planda tekrar egit
def ogren(metin):
    if metin in saldiri:
        return
    saldiri.append(metin)
    ogrenilenler.append(metin)
    with open(DOSYA, "a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([metin])
    threading.Thread(target=egit).start()


def saldiri_mi(metin):
    return model.predict(vektor.transform([metin]))[0] == 1


# Paneldeki grafik icin veri setinin ozeti
def veri_ozeti():
    return {"toplam": len(yazilar), "normal": etiketler.count(0), "saldiri": etiketler.count(1),
            "turler": turler, "egitim": len(egitim), "test": len(test)}


# 3 modeli ayni verilerle egitip test ediyoruz (program acilirken 1 kere)
def karsilastir_hesapla():
    with open("hoca_web_access.log", encoding="utf-8") as f:
        istekler = [unquote(s.split('"')[1].split(" ")[1]) for s in f if '"' in s]
    # Hocanin dosyasinda etiket yok: saldiri olan istekleri bakip elle belirledik
    izler = ["<script", "or 1=1", "union select", "../"]
    gercek = [1 if any(i in a.lower() for i in izler) else 0 for a in istekler]

    test_sayilari = vektor.transform(test)
    istek_sayilari = vektor.transform(istekler)
    modeller = [("Random Forest", RandomForestClassifier(n_estimators=100, random_state=1)),
                ("Decision Tree", DecisionTreeClassifier(random_state=1)),
                ("Lojistik Regresyon", LogisticRegression(max_iter=1000))]
    sonuclar = []
    for ad, m in modeller:
        m.fit(egitim_sayilari, egitim_etiket)
        tahmin = m.predict(test_sayilari)
        dogru = sum(1 for t, g in zip(tahmin, test_etiket) if t == g)
        yakalanan = sum(1 for t, g in zip(tahmin, test_etiket) if g == 1 and t == 1)
        yanlis_alarm = sum(1 for t, g in zip(tahmin, test_etiket) if g == 0 and t == 1)
        hoca_dogru = sum(1 for t, g in zip(m.predict(istek_sayilari), gercek) if t == g)
        sonuclar.append({"ad": ad, "dogruluk": round(dogru * 100 / len(test), 2), "yakalanan": yakalanan,
                         "saldiri": sum(test_etiket), "yanlis": yanlis_alarm,
                         "normal": len(test) - sum(test_etiket), "hoca": hoca_dogru, "istek": len(istekler)})
    return sonuclar


sonuc_tablosu = karsilastir_hesapla()


def karsilastir():
    return sonuc_tablosu
