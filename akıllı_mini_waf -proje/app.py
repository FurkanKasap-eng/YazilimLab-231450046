# app.py
# Web sitesi burada. Calistirmak icin: python app.py

import secrets

import pyotp
import qrcode
import qrcode.image.svg
from flask import Flask, redirect, render_template, request, session
from werkzeug.security import check_password_hash

import veritabani
import waf

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)            # oturum cerezini imzalamak icin
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"     # baska siteden gelen formlara cerez gitmesin


# Bu fonksiyon HER istekten once otomatik calisir
@app.before_request
def waf_kontrol():
    if waf.ayarlar["acik"] == False:
        return
    if request.endpoint in ["static"]:    # css dosyasini kontrol etmeye gerek yok
        return

    ip = request.remote_addr

    # 1) Bu IP banli mi?
    if waf.ip_banli_mi(ip):
        return render_template("ban.html", sure=waf.BAN_SURESI), 403

    # 2) Cok hizli istek atiyor mu?
    if waf.cok_istek_var_mi(ip):
        waf.ip_banla(ip)
        veritabani.kayit_ekle(ip, "Çok İstek", request.path, 0)
        return render_template("ban.html", sure=waf.BAN_SURESI), 429

    # 3) Gonderdigi yazilarda saldiri var mi?
    for alan, deger in request.values.items():
        puan, tur, bulunanlar = waf.puan_hesapla(deger)

        if puan >= waf.ayarlar["esik"]:
            if alan == "sifre":
                deger = "***"    # sifreyi kayitlara yazmiyoruz
            veritabani.kayit_ekle(ip, tur, deger, puan)
            waf.ceza_ver(ip)
            # kurallarin yakaladigi yeni saldiriyi model de ogrensin
            if alan != "sifre" and sum(k["puan"] for k in bulunanlar) >= 5:
                waf.ml.ogren(deger)
            return render_template("engel.html", puan=puan, tur=tur, bulunanlar=bulunanlar,
                                   esik=waf.ayarlar["esik"]), 403


@app.route("/")
def anasayfa():
    aranan = request.args.get("ara", "")
    urunler = veritabani.urun_ara(aranan)
    return render_template("anasayfa.html", urunler=urunler, aranan=aranan, acik=waf.ayarlar["acik"])


@app.route("/giris", methods=["GET", "POST"])
def giris():
    hata = ""
    if request.method == "POST":
        kullanici_adi = request.form.get("kullanici_adi", "")
        sifre = request.form.get("sifre", "")
        kullanici = veritabani.kullanici_bul(kullanici_adi)

        if kullanici and check_password_hash(kullanici["sifre"], sifre):
            # Sifre dogru ama daha giris yapmis sayilmaz, MFA kodu lazim
            session["bekleyen"] = kullanici_adi
            return redirect("/mfa")

        hata = "Kullanıcı adı veya şifre yanlış."
        veritabani.kayit_ekle(request.remote_addr, "Hatalı Giriş", kullanici_adi, 0)
        waf.ceza_ver(request.remote_addr)

    return render_template("giris.html", hata=hata)


@app.route("/mfa", methods=["GET", "POST"])
def mfa():
    if "bekleyen" not in session:
        return redirect("/giris")

    hata = ""
    qr = ""
    kullanici = veritabani.kullanici_bul(session["bekleyen"])
    totp = pyotp.TOTP(kullanici["mfa_anahtari"])

    if request.method == "POST":
        kod = request.form.get("kod", "")
        if totp.verify(kod, valid_window=1):
            veritabani.mfa_aktif_et(kullanici["kullanici_adi"])
            session.clear()
            session["giris"] = kullanici["kullanici_adi"]
            return redirect("/panel")

        hata = "Kod yanlış, tekrar dene."
        veritabani.kayit_ekle(request.remote_addr, "Hatalı Giriş", "MFA kodu yanlış", 0)
        waf.ceza_ver(request.remote_addr)

    # QR kod sadece ilk kurulumda gosterilir
    if kullanici["mfa_aktif"] == 0:
        link = totp.provisioning_uri(name=kullanici["kullanici_adi"], issuer_name="Mini WAF")
        resim = qrcode.make(link, image_factory=qrcode.image.svg.SvgPathImage)
        qr = resim.to_string(encoding="unicode")

    return render_template("mfa.html", qr=qr, hata=hata)


@app.route("/panel")
def panel():
    if "giris" not in session:
        return redirect("/giris")

    sayilar = {
        "SQL Injection": veritabani.kayit_say("SQL Injection"),
        "XSS": veritabani.kayit_say("XSS"),
        "Çok İstek": veritabani.kayit_say("Çok İstek"),
        "ML Tahmini": veritabani.kayit_say("ML Tahmini"),
        "Hatalı Giriş": veritabani.kayit_say("Hatalı Giriş")
    }
    return render_template("panel.html", sayilar=sayilar, ayarlar=waf.ayarlar,
                           kurallar=waf.kurallar, kayitlar=veritabani.kayitlari_getir(), veri=waf.ml.veri_ozeti(), hoca=waf.hoca, modeller=waf.ml.karsilastir(), ogrenilenler=waf.ml.ogrenilenler,
                           toplam=sum(sayilar.values()), ceza=waf.cezalar.get(request.remote_addr, 0),
                           ceza_limiti=waf.CEZA_LIMITI)


@app.route("/waf-ac-kapat", methods=["POST"])
def waf_ac_kapat():
    if "giris" not in session:
        return redirect("/giris")

    waf.ayarlar["acik"] = not waf.ayarlar["acik"]
    return redirect("/panel")


@app.route("/esik-degistir", methods=["POST"])
def esik_degistir():
    if "giris" not in session:
        return redirect("/giris")

    yeni_esik = request.form.get("esik", type=int)
    if yeni_esik and 1 <= yeni_esik <= 20:
        waf.ayarlar["esik"] = yeni_esik
    return redirect("/panel")


@app.route("/cikis")
def cikis():
    session.clear()
    return redirect("/")


if __name__ == "__main__":
    veritabani.tablolari_olustur()
    app.run(host="127.0.0.1", port=8000)
