"""Tests für die Web-Ausgabe (web.py) und die Farbvariante der Bilder. Kein Netz nötig."""
import io
import re
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bilder  # noqa: E402
import morgenzeitung as mz  # noqa: E402
import test_bilder as tb  # noqa: E402
import test_offline as to  # noqa: E402
import web  # noqa: E402

HEUTE = datetime(2026, 12, 2, 6, 0)


def farbfoto(breite=1600, hoehe=1000) -> bytes:
    """Foto mit echter Farbe: drei verschieden verrauschte Kanäle (tb.foto ist praktisch grau)."""
    kanaele = [Image.effect_noise((breite, hoehe), s) for s in (40, 70, 100)]
    img = Image.merge("RGB", kanaele)
    puffer = io.BytesIO()
    img.save(puffer, "JPEG")
    return puffer.getvalue()


def ist_bunt(jpeg: bytes) -> bool:
    """Weichen die Farbkanäle pro Pixel voneinander ab? Bei Graustufen ist R = G = B,
    der Unterschied also null (Mittelwerte der Kanäle zu vergleichen taugt nicht: das
    Rauschen der Test-Fotos hat in jedem Kanal denselben Mittelwert)."""
    from PIL import ImageChops, ImageStat
    r, g, _ = Image.open(io.BytesIO(jpeg)).convert("RGB").split()
    return ImageStat.Stat(ImageChops.difference(r, g)).mean[0] > 5


# --------------------------------------------------------------------------- Bilder
def test_farbvariante_nur_auf_wunsch():
    b = bilder.standard({})
    roh = farbfoto()                                   # ein Bild für alle Aufrufe (Zufallsrauschen!)
    grau, bunt = bilder.aufbereiten_beide(roh, b, "Foto: dpa", farbe=True)
    assert Image.open(io.BytesIO(grau)).mode == "L"
    bild = Image.open(io.BytesIO(bunt))
    assert bild.mode == "RGB" and bild.size[0] == 1000 and ist_bunt(bunt)
    assert not ist_bunt(grau)
    # ohne farbe=True gibt es keine Farbfassung – und aufbereiten() liefert weiter Graustufen
    assert bilder.aufbereiten_beide(roh, b, "Foto: dpa")[1] is None
    alt = Image.open(io.BytesIO(bilder.aufbereiten(roh, b, "Foto: dpa")))
    assert alt.mode == "L" and alt.size == Image.open(io.BytesIO(grau)).size


def test_grafikfilter_gilt_auch_fuer_farbe():
    b = bilder.standard({})
    assert bilder.aufbereiten_beide(tb.grafik(), b, "", farbe=True) is None


def test_einsetzen_fuellt_farbliste_parallel():
    b = bilder.standard({})
    html = ('<p>a</p><figure class="bild"><img src="BILD:0" alt=""/></figure>'
            '<figure class="bild"><img src="BILD:1" alt=""/></figure><p>b</p>')
    roh = [(tb.grafik(), "Grafik: x"), (farbfoto(), "Foto: dpa")]    # erstes fliegt raus
    farbig = []
    text, grau = bilder.einsetzen(html, roh, b, farbig=farbig)
    assert len(grau) == len(farbig) == 1 and 'src="BILDNR:0"' in text
    assert ist_bunt(farbig[0]) and not ist_bunt(grau[0])


def test_web_farbe_ausschaltbar():
    b = bilder.standard({})
    b["web_farbe"] = False
    farbig = []
    _, grau = bilder.einsetzen('<figure class="bild"><img src="BILD:0" alt=""/></figure>',
                               [(farbfoto(), "Foto: dpa")], b, farbig=farbig)
    assert len(grau) == 1 and farbig == []


# --------------------------------------------------------------------------- Ausgabe
def artikel(titel, quelle="GA", bereich="", woerter=300, html="", bilder_=None, bunt=None,
            url="https://ga.example/x", kurz=False, anriss="Ein Anriss."):
    return mz.Artikel(quelle, titel, url, datetime(2026, 12, 2, 5, 30), anriss=anriss,
                      html=html or "<p>" + " ".join(["Wort"] * woerter) + ".</p>",
                      woerter=woerter, bereich=bereich, kurz=kurz,
                      bilder=bilder_ or [], bilder_farbe=bunt or [])


def beispiel_auswahl():
    grau = bilder.aufbereiten(farbfoto(), bilder.standard({}), "Foto: dpa")
    bunt = bilder.aufbereiten_beide(farbfoto(), bilder.standard({}), "Foto: dpa", farbe=True)[1]
    mit_bild = ('<p>Erster Absatz.</p><figure class="bild"><img src="BILDNR:0" alt="">'
                '<figcaption>Am Hafen. Foto: dpa</figcaption></figure><p>Schluss.</p>')
    return [
        artikel("Haushalt wackelt", "Süddeutsche Zeitung", "Deutschland & Welt", 500,
                html=mit_bild, bilder_=[grau], bunt=[bunt]),
        artikel("Zweiter Artikel", "Süddeutsche Zeitung", "Deutschland & Welt", 400),
        artikel("Bonn baut", "WDR", "Bonn & NRW", 300),
        artikel("Neue CPU", "heise", "Technik", 50, kurz=True, anriss="Schneller als je zuvor."),
    ]


def bauen(tmp_path, auswahl=None, cfg=None):
    cfg = cfg or to.config(tmp_path)
    web.standard(cfg)
    return web.bauen(cfg, auswahl or beispiel_auswahl(), tmp_path / "out", HEUTE), cfg


def test_ausgabe_dateien_und_farbbild(tmp_path):
    ziel, _ = bauen(tmp_path)
    assert ziel == tmp_path / "out" / "web" / "2026-12-02"
    namen = {p.name for p in ziel.iterdir()}
    assert {"index.html", "a1.html", "a2.html", "a3.html", "stil.css", "bilder"} <= namen
    assert "a4.html" not in namen                                  # Kurzmeldung: keine eigene Seite
    jpeg = (ziel / "bilder" / "a1_0.jpg").read_bytes()
    assert ist_bunt(jpeg)                                          # Farbe, nicht die Graustufenfassung
    a1 = (ziel / "a1.html").read_text()
    assert 'src="bilder/a1_0.jpg"' in a1 and 'width="1000"' in a1 and 'loading="lazy"' in a1
    assert "Foto: dpa" in a1 and "BILDNR" not in a1


def test_grau_als_rueckfall(tmp_path):
    auswahl = beispiel_auswahl()
    auswahl[0].bilder_farbe = []                                   # z. B. web_farbe = false
    ziel, _ = bauen(tmp_path, auswahl)
    assert not ist_bunt((ziel / "bilder" / "a1_0.jpg").read_bytes())


def test_titelseite(tmp_path):
    ziel, _ = bauen(tmp_path)
    s = (ziel / "index.html").read_text()
    assert "Mittwoch, 2. Dezember 2026" in s and "Testzeitung" in s
    assert s.count("Haushalt wackelt") == 1                        # Aufmacher nur einmal
    assert 'class="aufmacher mit-bild"' in s and "bilder/a1_0.jpg" in s
    assert 'href="a2.html"' in s and 'href="a3.html"' in s
    assert "Kurz notiert · heise" in s and "Schneller als je zuvor." in s
    # jeder Link auf eine Artikelseite führt zu einer Datei, die es gibt
    for ziel_link in re.findall(r'href="(a\d+\.html)"', s):
        assert (ziel / ziel_link).exists()


def test_blaettern_vor_und_zurueck(tmp_path):
    ziel, _ = bauen(tmp_path)
    a1, a2, a3 = [(ziel / f"a{i}.html").read_text() for i in (1, 2, 3)]
    assert 'href="a2.html"' in a1 and '<span class="vor"></span>' in a1      # erster: kein "Zurück"
    assert 'href="a1.html"' in a2 and 'href="a3.html"' in a2
    assert 'href="a2.html"' in a3 and '<span class="weiter"></span>' in a3   # letzter: kein "Weiter"
    assert 'href="index.html"' in a2                                         # Titelseite immer erreichbar


def test_kein_javascript_und_csp(tmp_path):
    ziel, _ = bauen(tmp_path)
    for seite in ziel.glob("*.html"):
        s = seite.read_text()
        assert "<script" not in s.lower()
        assert "Content-Security-Policy" in s and "default-src 'none'" in s


def test_sonderzeichen_und_unsichere_links(tmp_path):
    a = artikel('Titel mit <b>Tags</b> & "Anführungszeichen"', url="javascript:alert(1)",
                anriss='Anriss mit <img src=x onerror=alert(1)>')
    ziel, _ = bauen(tmp_path, [a])
    s = (ziel / "a1.html").read_text() + (ziel / "index.html").read_text()
    assert "<b>Tags</b>" not in s and "&lt;b&gt;Tags&lt;/b&gt;" in s
    assert "onerror=alert" not in s.replace("&lt;img src=x onerror=alert(1)&gt;", "")
    assert "javascript:" not in s                                  # kein Link auf javascript:
    assert "Original auf" not in s
    ok = artikel("Normal", url="https://www.beispiel.de/artikel/1")
    ziel, _ = bauen(tmp_path, [ok])
    assert 'href="https://www.beispiel.de/artikel/1"' in (ziel / "a1.html").read_text()
    assert "Original auf beispiel.de lesen" in (ziel / "a1.html").read_text()


def test_sprache_pro_artikel(tmp_path):
    a = artikel("Le Monde parle", "Le Monde", "Frankreich")
    a.sprache = "fr"
    ziel, _ = bauen(tmp_path, [a])
    assert '<html lang="fr">' in (ziel / "a1.html").read_text()


def test_neuaufbau_am_selben_tag_hinterlaesst_nichts(tmp_path):
    ziel, cfg = bauen(tmp_path)
    assert (ziel / "a3.html").exists()
    ziel, _ = bauen(tmp_path, [artikel("Nur einer")], cfg)          # kleinere Ausgabe am selben Tag
    assert not (ziel / "a3.html").exists() and (ziel / "a1.html").exists()
    web_ordner = tmp_path / "out" / "web"
    assert [p.name for p in web_ordner.iterdir() if p.name.startswith(".")] == []   # keine Reste


def test_aufraeumen_und_uebersicht(tmp_path):
    cfg = to.config(tmp_path)
    web.standard(cfg)
    ordner = tmp_path / "out"
    for tag in ("2026-11-20", "2026-11-29", "2026-12-01"):
        (ordner / "web" / tag).mkdir(parents=True)
        (ordner / "web" / tag / "index.html").write_text("x")
    (ordner / "web" / "eigene-datei").mkdir()                       # fremde Ordner bleiben unangetastet
    web.bauen(cfg, beispiel_auswahl(), ordner, HEUTE)                # aufbewahren_tage = 7
    namen = sorted(p.name for p in (ordner / "web").iterdir() if p.is_dir())
    assert namen == ["2026-11-29", "2026-12-01", "2026-12-02", "eigene-datei"]
    s = (ordner / "web" / "index.html").read_text()
    assert s.index("2026-12-02/") < s.index("2026-12-01/") < s.index("2026-11-29/")
    assert "Jetzt lesen" in s and "2026-11-20" not in s
    assert (ordner / "web" / "stil.css").exists()


def test_epub_link_nur_wenn_epub_da(tmp_path):
    ziel, cfg = bauen(tmp_path)
    assert ".epub" not in (ziel / "index.html").read_text()
    (tmp_path / "out" / "Morgenzeitung-2026-12-02.epub").write_bytes(b"PK")
    ziel, _ = bauen(tmp_path, None, cfg)
    assert 'href="../../Morgenzeitung-2026-12-02.epub"' in (ziel / "index.html").read_text()


def test_downloadseite_verlinkt_web(tmp_path):
    cfg = to.config(tmp_path)
    ordner = tmp_path / "out"
    ordner.mkdir()
    (ordner / "Morgenzeitung-2026-12-02.epub").write_bytes(b"PK")
    mz.downloadseite(cfg, ordner)
    assert "web/" not in (ordner / "index.html").read_text()        # noch keine Web-Ausgabe
    web.standard(cfg)
    web.bauen(cfg, beispiel_auswahl(), ordner, HEUTE)
    mz.downloadseite(cfg, ordner)
    s = (ordner / "index.html").read_text()
    assert 'href="web/"' in s and s.index("Heute laden") < s.index("Im Browser lesen")


# --------------------------------------------------------------------------- Einbindung
def test_main_baut_beides_und_web_fehler_kippt_epub_nicht(tmp_path, monkeypatch):
    cfg_pfad = tmp_path / "config.toml"
    to.config(tmp_path)                                             # schreibt config.toml
    monkeypatch.setattr(mz, "Netz", to.FakeNetz)
    assert mz.main(["--config", str(cfg_pfad)]) == 0
    ordner = tmp_path / "out"
    assert list(ordner.glob("Morgenzeitung-*.epub"))
    heute_web = ordner / "web" / datetime.now().strftime("%Y-%m-%d")
    assert (heute_web / "index.html").exists() and (heute_web / "a1.html").exists()

    def kaputt(*a, **k):
        raise RuntimeError("Web kaputt")
    monkeypatch.setattr(web, "bauen", kaputt)
    for f in ordner.glob("Morgenzeitung-*.epub"):
        f.unlink()
    assert mz.main(["--config", str(cfg_pfad)]) == 0                # EPUB trotzdem fertig
    assert list(ordner.glob("Morgenzeitung-*.epub"))


def test_web_abschaltbar(tmp_path, monkeypatch):
    cfg_pfad = tmp_path / "config.toml"
    to.config(tmp_path)
    cfg_pfad.write_text("[web]\naktiv = false\n" + cfg_pfad.read_text())
    monkeypatch.setattr(mz, "Netz", to.FakeNetz)
    assert mz.main(["--config", str(cfg_pfad)]) == 0
    assert not (tmp_path / "out" / "web").exists()
