"""Web-Ausgabe der Morgenzeitung: dieselbe Auswahl wie im EPUB, aber als Webseiten für
den Browser (gedacht für das iPad, läuft überall).

Aufbau im Ausgabe-Ordner – alles statische Dateien, der vorhandene Mini-Webserver
(`python -m http.server`) liefert sie einfach mit aus:

    ausgaben/
      index.html                  Download-Seite für den Tolino (verlinkt hierher)
      Morgenzeitung-2026-12-02.epub
      web/
        index.html                Übersicht: heutige Ausgabe groß, ältere darunter
        2026-12-02/
          index.html              Titelseite: Aufmacher, Bereiche, Kurz notiert
          a1.html, a2.html …      ein Artikel pro Seite, mit Vor/Zurück
          bilder/a1_0.jpg …       Fotos in Farbe (Graustufen, falls web_farbe = false)
          stil.css

Gestaltungsregeln:
  * Kein JavaScript. Die Seiten bestehen aus HTML und einer CSS-Datei; das ist schnell,
    robust und braucht nichts außer dem Webserver.
  * Eine Content-Security-Policy im <head> verbietet Skripte und fremde Inhalte. Artikeltexte
    stammen aus dem Netz; so kann auch ein manipulierter Text nichts ausführen.
  * Die Titelseite nutzt CSS-Grid: Auf dem iPad hochkant stehen zwei Spalten nebeneinander,
    quer drei, auf dem Handy eine – ohne eine einzige Medienabfrage.
  * Größen in rem/em, Schrift mit Serifen, `hyphens: auto` + `lang` pro Artikel für saubere
    Silbentrennung (Deutsch und Französisch).
"""
import html
import io
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path

from layout import WOCHENTAGE, _gruppieren, _vorspann_noetig, datum_lang, esc

log = logging.getLogger("morgenzeitung.web")

AUSGABE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}$")

CSP = ("default-src 'none'; img-src 'self'; style-src 'self'; "
       "base-uri 'none'; form-action 'none'")


def standard(cfg: dict) -> dict:
    w = cfg.setdefault("web", {})
    w.setdefault("aktiv", True)
    w.setdefault("aufbewahren_tage", cfg["zeitung"]["aufbewahren_tage"])
    return w


CSS = """
:root {
  --papier: #fbf9f4; --tinte: #1b1b1b; --leise: #5c5a55; --linie: #1b1b1b; --feinlinie: #d8d4ca;
  --serif: "Iowan Old Style", "Charter", "Georgia", "Times New Roman", serif;
  --sans: -apple-system, "Helvetica Neue", Arial, sans-serif;
  color-scheme: light dark;
}
@media (prefers-color-scheme: dark) {
  :root { --papier: #161616; --tinte: #ece9e2; --leise: #a29f97; --linie: #ece9e2; --feinlinie: #3a3a38; }
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--papier); color: var(--tinte);
       font: 1.2rem/1.5 var(--serif);
       padding: 0 max(1.2rem, env(safe-area-inset-right)) 3rem max(1.2rem, env(safe-area-inset-left)); }
a { color: inherit; }
.seite { max-width: 72rem; margin: 0 auto; }
.klein { font-family: var(--sans); font-size: .72rem; color: var(--leise); }

/* --- Zeitungskopf ---------------------------------------------------------------- */
.kopf { text-align: center; padding-top: max(1.2rem, env(safe-area-inset-top)); }
.marke { font-size: clamp(2.2rem, 7vw, 3.6rem); font-weight: bold; letter-spacing: .05em;
         line-height: 1.1; margin: 0; }
.marke a { text-decoration: none; }
.untertitel { font-family: var(--sans); font-size: .8rem; letter-spacing: .14em;
              text-transform: uppercase; color: var(--leise); margin: .3rem 0 0; }
.datumszeile { font-family: var(--sans); font-size: .8rem; letter-spacing: .04em;
               border-top: 3px double var(--linie); border-bottom: 1px solid var(--linie);
               padding: .4rem 0; margin: .8rem 0 1.6rem; }

/* --- Aufmacher ------------------------------------------------------------------- */
.aufmacher { display: grid; gap: 1.2rem 2rem; margin-bottom: 2rem; padding-bottom: 1.6rem;
             border-bottom: 1px solid var(--linie); }
@media (min-width: 46rem) { .aufmacher.mit-bild { grid-template-columns: 3fr 2fr; } }
.aufmacher figure { margin: 0; }
.aufmacher img { width: 100%; height: auto; display: block; }
.aufmacher h2 { font-size: clamp(1.7rem, 4.4vw, 2.5rem); line-height: 1.12; margin: .2rem 0 .6rem;
                hyphens: manual; -webkit-hyphens: manual; }
.aufmacher h2 a { text-decoration: none; }
.aufmacher p { margin: 0 0 .6rem; }

.kicker { font-family: var(--sans); font-size: .7rem; font-weight: bold; letter-spacing: .12em;
          text-transform: uppercase; margin: 0 0 .3rem; }
.kicker.leise { color: var(--leise); }

/* --- Bereiche und Karten -------------------------------------------------------- */
.bereich { margin-top: 2.2rem; }
.band { font-family: var(--sans); font-size: .85rem; font-weight: bold; letter-spacing: .14em;
        text-transform: uppercase; border-left: 1rem solid var(--linie); padding-left: .55rem;
        margin: 0 0 .2rem; display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; }
.rubrik { font-family: var(--sans); font-size: .72rem; font-weight: bold; letter-spacing: .12em;
          text-transform: uppercase; border-bottom: 1px solid var(--linie);
          margin: 1.2rem 0 .8rem; padding-bottom: .2rem; }
.karten { display: grid; grid-template-columns: repeat(auto-fill, minmax(17rem, 1fr));
          gap: 0 2.2rem; }
.karte { border-top: 1px solid var(--feinlinie); padding: .9rem 0 1rem; }
.karte h3 { font-size: 1.2rem; line-height: 1.25; margin: 0 0 .35rem; hyphens: manual; -webkit-hyphens: manual; }
.karte h3 a { text-decoration: none; display: block; }
.karte p { font-size: .98rem; line-height: 1.4; margin: 0 0 .3rem; color: var(--tinte); }
.karte p.kicker { font-size: .7rem; line-height: 1.3; margin: 0 0 .3rem; color: var(--leise); }
.karte h3 a:active { opacity: .6; }
.meldung { border-top: 1px solid var(--feinlinie); padding: .7rem 0; }
.meldung b { display: block; margin-bottom: .15rem; }
.meldung p { margin: 0; font-size: .98rem; line-height: 1.4; }

.fuss { margin-top: 3rem; border-top: 3px double var(--linie); padding-top: 1rem; text-align: center; }
.fuss p { margin: .3rem 0; }

/* --- Artikelseite ---------------------------------------------------------------- */
.artikel { max-width: 38rem; margin: 0 auto; }
.zurueck { font-family: var(--sans); font-size: .8rem; padding-top: max(1rem, env(safe-area-inset-top)); }
.zurueck a { text-decoration: none; display: inline-block; padding: .5rem 0; }
.artikel .band { margin-top: .6rem; }
.artikel h1 { font-size: clamp(1.7rem, 5vw, 2.2rem); line-height: 1.14; margin: .5rem 0 .6rem;
              hyphens: manual; -webkit-hyphens: manual; }
.dachzeile { font-weight: bold; margin: 1rem 0 0; }
.vorspann { font-weight: bold; margin: 0 0 .8rem; }
.meta { font-family: var(--sans); font-size: .75rem; color: var(--leise); margin: 0 0 1.4rem;
        padding-bottom: .8rem; border-bottom: 1px solid var(--feinlinie); }
.text p { margin: 0 0 .9rem; hyphens: auto; -webkit-hyphens: auto; }
.text > p:first-child::first-line { font-weight: bold; }
.text h2, .text h3 { font-size: 1.1rem; margin: 1.6rem 0 .4rem; }
.text ul, .text ol { margin: 0 0 .9rem 1.3rem; padding: 0; }
.text li { margin-bottom: .3rem; }
.text blockquote { margin: 1.2rem 0; padding: .1rem 0 .1rem 1rem; border-left: 3px solid var(--linie);
                   font-style: italic; }
.text blockquote p { margin-bottom: .4rem; }
.ende { text-align: left; }
figure.bild { margin: 1.4rem -1.2rem; padding: 0; }
@media (min-width: 46rem) { figure.bild { margin-left: -2rem; margin-right: -2rem; } }
figure.bild img { width: 100%; height: auto; display: block; }
figcaption { font-family: var(--sans); font-size: .72rem; line-height: 1.35; color: var(--leise);
             padding: .4rem 1.2rem 0; }
@media (min-width: 46rem) { figcaption { padding-left: 2rem; padding-right: 2rem; } }
.original { font-family: var(--sans); font-size: .8rem; margin: 1.6rem 0 0; }

.blaettern { display: grid; grid-template-columns: 1fr auto 1fr; gap: .8rem; align-items: stretch;
             margin-top: 2.4rem; padding-top: 1rem; border-top: 3px double var(--linie);
             font-family: var(--sans); font-size: .85rem; }
.blaettern a, .blaettern span { display: block; padding: .8rem .2rem; text-decoration: none; }
.blaettern .vor { text-align: left; }
.blaettern .weiter { text-align: right; }
.blaettern .titel { font-family: var(--serif); font-size: 1rem; display: block; margin-top: .15rem;
                    line-height: 1.25; }
.blaettern .mitte { text-align: center; align-self: center; font-weight: bold; }

/* --- Übersicht der Ausgaben ------------------------------------------------------- */
.heute { display: block; border: 3px solid var(--linie); padding: 1.2rem; text-align: center;
         font-size: 1.6rem; font-weight: bold; text-decoration: none; margin: 1rem 0 2rem; }
.heute small { display: block; font-family: var(--sans); font-size: .8rem; font-weight: normal; margin-top: .3rem; }
.liste-ausgaben a { display: block; padding: .8rem 0; border-top: 1px solid var(--feinlinie); text-decoration: none; }
"""


def _kopf(titel: str, sprache: str = "de") -> str:
    """Gemeinsamer <head>: Viewport, CSP, Stylesheet und die Angaben, mit denen das iPad die
    Seite als eigenes Symbol auf den Home-Bildschirm legen kann (Teilen → Zum Home-Bildschirm).
    Alle Seiten liegen im selben Ordner wie ihre stil.css, daher der einfache Pfad."""
    return (f'<!DOCTYPE html>\n<html lang="{esc(sprache)}"><head><meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
            f'<meta name="referrer" content="no-referrer">\n'
            f'<meta name="apple-mobile-web-app-capable" content="yes">\n'
            f'<meta name="apple-mobile-web-app-title" content="Morgenzeitung">\n'
            f'<meta name="color-scheme" content="light dark">\n'
            f'<title>{esc(titel)}</title>\n<link rel="stylesheet" href="stil.css">\n</head><body>\n')


def _bild_attribute(jpeg: bytes) -> str:
    """Breite und Höhe ins <img>: Der Browser reserviert den Platz, bevor das Bild da ist,
    und die Seite springt beim Laden nicht."""
    try:
        from PIL import Image
        w, h = Image.open(io.BytesIO(jpeg)).size
        return f' width="{w}" height="{h}"'
    except Exception:
        return ""


def _sicherer_link(url: str) -> str:
    """Nur http(s)-Adressen werden zu Links – nie javascript: o. Ä. aus einem Feed."""
    return url if re.match(r"https?://", url or "", re.I) else ""


def _text_mit_bildern(a, praefix: str, ziel: Path) -> str:
    """Platzhalter BILDNR:n → echte Datei in bilder/. Farbfassung, wenn vorhanden."""
    text = a.html
    farbig = getattr(a, "bilder_farbe", None) or []
    for n, grau in enumerate(getattr(a, "bilder", [])):
        daten = farbig[n] if n < len(farbig) and farbig[n] else grau
        name = f"bilder/{praefix}_{n}.jpg"
        (ziel / name).write_bytes(daten)
        text = text.replace(f'src="BILDNR:{n}"', f'src="{name}"{_bild_attribute(daten)} loading="lazy"')
    return text


def _lesereihenfolge(auswahl: list, wpm: int) -> tuple[list[dict], list[tuple[str, list]]]:
    """Gibt (seiten, bereiche) zurück. `seiten` sind alle Artikel mit eigener Seite in der
    Reihenfolge der Zeitung (für Vor/Zurück); `bereiche` ist die Gliederung der Titelseite:
    [(bereich, [gruppe, …])] mit gruppe = {quelle, kurz, eintraege}."""
    seiten, bereiche = [], []
    for bereich, gruppen in _gruppieren(auswahl):
        gruppen_ausgabe = []
        for quelle, arts in gruppen:
            kurz = all(getattr(a, "kurz", False) for a in arts)
            eintraege = []
            for a in arts:
                eintrag = {"a": a, "minuten": max(1, round(a.woerter / wpm)), "bereich": bereich,
                           "quelle": quelle, "datei": None}
                if not kurz:
                    eintrag["datei"] = f"a{len(seiten) + 1}.html"
                    seiten.append(eintrag)
                eintraege.append(eintrag)
            gruppen_ausgabe.append({"quelle": quelle, "kurz": kurz, "eintraege": eintraege})
        bereiche.append((bereich, gruppen_ausgabe))
    return seiten, bereiche


def _kicker(e: dict) -> str:
    a = e["a"]
    return " · ".join(x for x in [e["quelle"], a.ressort] if x)


def _artikelseite(cfg: dict, e: dict, vor: dict | None, nach: dict | None,
                  heute: datetime, ziel: Path) -> str:
    z = cfg["zeitung"]
    a = e["a"]
    praefix = e["datei"].removesuffix(".html")
    text = _text_mit_bildern(a, praefix, ziel).rstrip()
    # Schlusszeichen ■ ans Ende des letzten Absatzes – wie im EPUB
    schluss = ""
    if text.endswith("</p>"):
        text = text[:-4] + "&#160;■</p>"
    else:
        schluss = '<p class="ende">■</p>'
    kicker = " · ".join(x for x in [e["quelle"], a.ressort,
                                    a.zeit.strftime("%H:%M Uhr") if a.zeit else ""] if x)
    meta = " · ".join(x for x in [f"Von {a.autor}" if a.autor else "",
                                  f"{e['minuten']} Min. Lesezeit"] if x)
    dach = f'<p class="dachzeile">{esc(a.dachzeile)}</p>' if getattr(a, "dachzeile", "") else ""
    vorspann = f'<p class="vorspann">{esc(a.anriss)}</p>' if _vorspann_noetig(a.anriss, a.html) else ""
    link = _sicherer_link(a.url)
    original = (f'<p class="original"><a href="{esc(link)}" rel="noopener noreferrer">'
                f'Original auf {esc(urlhost(link))} lesen ↗</a></p>') if link else ""

    def nachbar(n, richtung, klasse):
        if n is None:
            return f'<span class="{klasse}"></span>'
        pfeil = "← Zurück" if richtung == "vor" else "Weiter →"
        return (f'<a class="{klasse}" href="{n["datei"]}">{pfeil}'
                f'<span class="titel">{esc(n["a"].titel)}</span></a>')

    blaettern = (f'<nav class="blaettern">{nachbar(vor, "vor", "vor")}'
                 f'<a class="mitte" href="index.html">Titelseite</a>{nachbar(nach, "weiter", "weiter")}</nav>')
    return (_kopf(f"{a.titel} – {z['titel']}", a.sprache or "de") + '<div class="artikel">'
            f'<p class="zurueck"><a href="index.html">← {esc(z["titel"])} · {WOCHENTAGE[heute.weekday()]}</a></p>'
            f'<p class="band">{esc(e["bereich"])}</p>'
            f'<p class="kicker leise">{esc(kicker)}</p>{dach}<h1>{esc(a.titel)}</h1>'
            f'{vorspann}<p class="meta">{esc(meta)}</p>'
            f'<div class="text">{text}</div>{schluss}{original}{blaettern}</div></body></html>')


def urlhost(url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(url).netloc.removeprefix("www.") or url


def _titelseite(cfg: dict, bereiche: list, seiten: list, heute: datetime, anzahl: int,
                quellen: int, minuten_gesamt: int, epub_name: str | None,
                aufmacher_bild: str | None) -> str:
    z = cfg["zeitung"]
    nummer = heute.timetuple().tm_yday
    teile = [_kopf(f"{z['titel']} – {datum_lang(heute)}", "de")]
    teile.append('<div class="seite"><header class="kopf">'
                 f'<h1 class="marke"><a href="index.html">{esc(z["titel"])}</a></h1>'
                 + (f'<p class="untertitel">{esc(z["untertitel"])}</p>' if z.get("untertitel") else "")
                 + f'<p class="datumszeile">{datum_lang(heute)} · Nr. {nummer} · '
                   f'{minuten_gesamt} Min. Lesezeit</p></header>')

    if seiten:
        e = seiten[0]
        a = e["a"]
        bild = (f'<figure><a href="{e["datei"]}"><img src="{esc(aufmacher_bild)}" alt=""></a></figure>'
                if aufmacher_bild else "")
        anriss = (a.anriss or "")[:360]
        text = (f'<div><p class="kicker">{esc(_kicker(e))} · {e["minuten"]} Min.</p>'
                f'<h2><a href="{e["datei"]}">{esc(a.titel)}</a></h2>'
                + (f'<p>{esc(anriss)}</p>' if anriss else "") + '</div>')
        teile.append(f'<section class="aufmacher{" mit-bild" if bild else ""}">{text}{bild}</section>')

    for bereich, gruppen in bereiche:
        minuten = max(1, round(sum(x["minuten"] for g in gruppen for x in g["eintraege"])))
        teile.append(f'<section class="bereich"><p class="band"><span>{esc(bereich)}</span>'
                     f'<span class="klein">{minuten} Min.</span></p>')
        for g in gruppen:
            if g["kurz"]:
                teile.append(f'<p class="rubrik">Kurz notiert · {esc(g["quelle"])}</p><div class="karten">')
                for x in g["eintraege"]:
                    a = x["a"]
                    teile.append(f'<div class="meldung"><b>{esc(a.titel)}</b>'
                                 f'<p>{esc(a.anriss)}</p></div>')
                teile.append("</div>")
                continue
            # Der Aufmacher steht schon oben und kommt nicht doppelt; bleibt nichts übrig,
            # entfällt auch die Rubrik-Überschrift
            uebrig = [x for x in g["eintraege"] if not (seiten and x is seiten[0])]
            if not uebrig:
                continue
            teile.append(f'<p class="rubrik">{esc(g["quelle"])}</p><div class="karten">')
            for x in uebrig:
                a = x["a"]
                kicker = " · ".join(s for s in [a.ressort, f"{x['minuten']} Min."] if s)
                anriss = (a.anriss or "")[:220]
                teile.append(f'<article class="karte"><p class="kicker leise">{esc(kicker)}</p>'
                             f'<h3><a href="{x["datei"]}" lang="{esc(a.sprache or "de")}">{esc(a.titel)}</a></h3>'
                             + (f'<p>{esc(anriss)}</p>' if anriss else "") + '</article>')
            teile.append("</div>")
        teile.append("</section>")

    fuss = [f"<p>{anzahl} Beiträge aus {quellen} Quellen.</p>"]
    if epub_name:
        fuss.append(f'<p><a href="../../{esc(epub_name)}">Diese Ausgabe als EPUB laden</a></p>')
    fuss.append('<p><a href="../index.html">Ältere Ausgaben</a></p>')
    teile.append(f'<footer class="fuss klein">{"".join(fuss)}</footer></div></body></html>')
    return "\n".join(teile)


def ausgabe_schreiben(cfg: dict, auswahl: list, ordner: Path, heute: datetime) -> Path:
    """Schreibt die Ausgabe nach <ordner>/web/<datum>/ und gibt diesen Ordner zurück."""
    z = cfg["zeitung"]
    wpm = z["woerter_pro_minute"]
    datum = heute.strftime("%Y-%m-%d")
    web = ordner / "web"
    web.mkdir(parents=True, exist_ok=True)

    # In einen Nebenordner bauen und erst am Ende umbenennen: Wer gerade die Seite offen
    # hat oder lädt, sieht nie eine halbfertige Ausgabe.
    neu = web / f".neu-{datum}"
    if neu.exists():
        shutil.rmtree(neu)
    (neu / "bilder").mkdir(parents=True)
    (neu / "stil.css").write_text(CSS.strip() + "\n", encoding="utf-8")

    seiten, bereiche = _lesereihenfolge(auswahl, wpm)
    for i, e in enumerate(seiten):
        vor = seiten[i - 1] if i > 0 else None
        nach = seiten[i + 1] if i + 1 < len(seiten) else None
        (neu / e["datei"]).write_text(_artikelseite(cfg, e, vor, nach, heute, neu), encoding="utf-8")

    # Bild des Aufmachers auch auf der Titelseite zeigen (sein erstes Foto, falls es eins gibt)
    aufmacher_bild = None
    if seiten:
        kandidat = f"bilder/{seiten[0]['datei'].removesuffix('.html')}_0.jpg"
        if (neu / kandidat).exists():
            aufmacher_bild = kandidat

    quellen = len(dict.fromkeys(a.quelle for a in auswahl))
    minuten_gesamt = max(1, round(sum(a.woerter for a in auswahl) / wpm))
    epub = ordner / f"Morgenzeitung-{datum}.epub"
    (neu / "index.html").write_text(
        _titelseite(cfg, bereiche, seiten, heute, len(auswahl), quellen, minuten_gesamt,
                    epub.name if epub.exists() else None, aufmacher_bild),
        encoding="utf-8")

    ziel = web / datum
    if ziel.exists():
        alt = web / f".alt-{datum}"
        if alt.exists():
            shutil.rmtree(alt)
        ziel.rename(alt)
        neu.rename(ziel)
        shutil.rmtree(alt)
    else:
        neu.rename(ziel)
    return ziel


def aufraeumen(ordner: Path, tage: int, heute: datetime):
    """Löscht Ausgaben, deren Datum (aus dem Ordnernamen) älter als `tage` Tage ist."""
    web = ordner / "web"
    if not web.exists():
        return
    for d in web.iterdir():
        if d.is_dir() and AUSGABE_NAME.match(d.name):
            try:
                alter = (heute.date() - datetime.strptime(d.name, "%Y-%m-%d").date()).days
            except ValueError:
                continue
            if alter > tage:
                shutil.rmtree(d)
                log.info("Alte Web-Ausgabe gelöscht: %s", d.name)


def uebersicht(cfg: dict, ordner: Path):
    """web/index.html: die neueste Ausgabe als großer Knopf, ältere darunter."""
    web = ordner / "web"
    web.mkdir(parents=True, exist_ok=True)
    (web / "stil.css").write_text(CSS.strip() + "\n", encoding="utf-8")
    ausgaben = sorted((d.name for d in web.iterdir()
                       if d.is_dir() and AUSGABE_NAME.match(d.name) and (d / "index.html").exists()),
                      reverse=True)
    zeilen = []
    for i, name in enumerate(ausgaben):
        d = datetime.strptime(name, "%Y-%m-%d")
        if i == 0:
            zeilen.append(f'<a class="heute" href="{name}/">Jetzt lesen<small>{datum_lang(d)}</small></a>')
            if len(ausgaben) > 1:
                zeilen.append('<p class="rubrik">Ältere Ausgaben</p><div class="liste-ausgaben">')
        else:
            zeilen.append(f'<a href="{name}/">{datum_lang(d)}</a>')
    if len(ausgaben) > 1:
        zeilen.append("</div>")
    seite = (_kopf(f"{cfg['zeitung']['titel']} – Ausgaben", "de")
             + f'<div class="seite"><header class="kopf"><h1 class="marke">{esc(cfg["zeitung"]["titel"])}</h1></header>'
             + ("".join(zeilen) or "<p>Noch keine Ausgabe vorhanden.</p>")
             + '<p class="fuss klein"><a href="../">Zur Download-Seite</a></p></div></body></html>')
    (web / "index.html").write_text(seite, encoding="utf-8")


def bauen(cfg: dict, auswahl: list, ordner: Path, heute: datetime) -> Path:
    """Hauptfunktion: Ausgabe schreiben, alte aufräumen, Übersicht erneuern."""
    standard(cfg)
    ziel = ausgabe_schreiben(cfg, auswahl, ordner, heute)
    aufraeumen(ordner, cfg["web"]["aufbewahren_tage"], heute)
    uebersicht(cfg, ordner)
    groesse = sum(f.stat().st_size for f in ziel.rglob("*") if f.is_file())
    log.info("Web-Ausgabe geschrieben: %s (%d KB)", ziel, groesse // 1024)
    return ziel
