# veritabani.py
# Veritabani islemleri burada. SQLite kullandik, tek dosya: veriler.db

import sqlite3
from datetime import datetime

import pyotp
from werkzeug.security import generate_password_hash


def baglan():
    baglanti = sqlite3.connect("veriler.db")
    baglanti.row_factory = sqlite3.Row    # sutunlara ismiyle ulasmak icin
    return baglanti


def tablolari_olustur():
    db = baglan()
    db.execute("CREATE TABLE IF NOT EXISTS kullanicilar (kullanici_adi TEXT, sifre TEXT, mfa_anahtari TEXT, mfa_aktif INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS urunler (ad TEXT, fiyat TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS kayitlar (zaman TEXT, ip TEXT, tur TEXT, veri TEXT, puan INTEGER)")

    # Ilk calistirmada yonetici ve ornek urunler eklenir
    if kullanici_bul("admin") is None:
        sifre = generate_password_hash("Admin123!")
        anahtar = pyotp.random_base32()
        db.execute("INSERT INTO kullanicilar VALUES (?, ?, ?, ?)", ("admin", sifre, anahtar, 0))
        db.execute("INSERT INTO urunler VALUES (?, ?)", ("Klavye", "750 TL"))
        db.execute("INSERT INTO urunler VALUES (?, ?)", ("Mouse", "400 TL"))
        db.execute("INSERT INTO urunler VALUES (?, ?)", ("Monitör", "5200 TL"))
        db.execute("INSERT INTO urunler VALUES (?, ?)", ("Kulaklık", "900 TL"))
    urunleri_yukle(db)
    db.commit()
    db.close()


def kullanici_bul(kullanici_adi):
    db = baglan()
    # Guvenli sorgu: ? isareti sayesinde yazilan sey komut degil, veri sayilir
    kullanici = db.execute("SELECT * FROM kullanicilar WHERE kullanici_adi = ?", (kullanici_adi,)).fetchone()
    db.close()
    return kullanici


def mfa_aktif_et(kullanici_adi):
    db = baglan()
    db.execute("UPDATE kullanicilar SET mfa_aktif = 1 WHERE kullanici_adi = ?", (kullanici_adi,))
    db.commit()
    db.close()


def urun_ara(aranan):
    db = baglan()
    # DIKKAT: Bu sorgu bilerek guvensiz yazildi.
    # WAF kapaliyken saldirinin calistigini gostermek icin.
    sorgu = "SELECT ad, fiyat FROM urunler WHERE ad LIKE '%" + aranan + "%'"
    try:
        urunler = db.execute(sorgu).fetchall()
    except sqlite3.Error:
        urunler = []
    db.close()
    return urunler


def kayit_ekle(ip, tur, veri, puan):
    db = baglan()
    zaman = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    db.execute("INSERT INTO kayitlar VALUES (?, ?, ?, ?, ?)", (zaman, ip, tur, veri, puan))
    db.commit()
    db.close()


def kayitlari_getir():
    db = baglan()
    kayitlar = db.execute("SELECT * FROM kayitlar ORDER BY rowid DESC LIMIT 20").fetchall()
    db.close()
    return kayitlar


def kayit_say(tur):
    db = baglan()
    sonuc = db.execute("SELECT COUNT(*) FROM kayitlar WHERE tur = ?", (tur,)).fetchone()
    db.close()
    return sonuc[0]


# Magazadaki urunler: eksik olanlar eklenir
def urunleri_yukle(db):
    urunler = [
        ("Klavye", "750 TL"),
        ("Mouse", "400 TL"),
        ("Monitör", "4300 TL"),
        ("Kulaklık", "900 TL"),
        ("Mouse Pad", "180 TL"),
        ("Mekanik Klavye", "1450 TL"),
        ("Kablosuz Klavye", "980 TL"),
        ("Oyuncu Klavye", "1890 TL"),
        ("Kablosuz Mouse", "520 TL"),
        ("Oyuncu Mouse", "850 TL"),
        ("24 inç Monitör", "5200 TL"),
        ("27 inç Monitör", "7900 TL"),
        ("Kavisli Monitör", "9400 TL"),
        ("Bluetooth Kulaklık", "1350 TL"),
        ("Oyuncu Kulaklık", "1100 TL"),
        ("Full HD Webcam", "990 TL"),
        ("1 TB SSD Disk", "2400 TL"),
        ("64 GB USB Bellek", "260 TL"),
        ("Dizüstü Laptop", "28500 TL"),
        ("Hoparlör Seti", "760 TL"),
    ]
    for ad, fiyat in urunler:
        if db.execute("SELECT 1 FROM urunler WHERE ad = ?", (ad,)).fetchone() is None:
            db.execute("INSERT INTO urunler VALUES (?, ?)", (ad, fiyat))
