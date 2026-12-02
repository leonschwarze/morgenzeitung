# Morgenzeitung für den Tolino

Jeden Morgen um 05:50 Uhr baut der Raspberry Pi eine EPUB-Zeitung für ca. 20 Minuten Lektüre:
die wichtigsten Artikel der SZ (immer mit der Seite Drei), dazu WDR (Bonn & Landespolitik),
franceinfo, Le Monde und heise – plus zwei Longreads aus der aktuellen ZEIT-Ausgabe. Am Tolino öffnest du ein Lesezeichen, tippst auf
„Heute laden“ – fertig.

SZ und ZEIT kommen aus den fertigen EPUB-Ausgaben deiner Abos, alles andere aus frei
zugänglichen Feeds. Fehlt die SZ an einem Morgen, springt die Tagesschau ein.

## So funktioniert es

```
 RSS-Feeds  ──►  Volltext holen  ──►  Auswahl nach   ──►  EPUB bauen  ──►  Download-Seite
 4 Quellen       (trafilatura)        Wortbudget          (ebooklib)       index.html im
                                      20 min × 230/min                     Heimnetz, Port 8080
```

| Datei | Aufgabe |
|---|---|
| `morgenzeitung.py` | Nachrichten holen, auswählen, EPUB bauen |
| `bilder.py` | Fotos in Graustufen umwandeln, verkleinern, Infografiken aussortieren |
| `layout.py` | Gestaltung: Titelblatt, Inhaltsseite, Artikelseiten, CSS |
| `web.py` | Web-Ausgabe für den Browser (iPad): Titelseite, Einzelartikel, Farbfotos |
| `ausgabe.py` | fertige Ausgaben (SZ, ZEIT) holen, zerlegen und Artikel nach Ressorts auswählen |
| `config.toml` | Quellen, Lesezeit, Titel |
| `crontab.example` | startet das Programm jeden Morgen |
| `umzug.sh` | einmaliger Umzug der Nutzerdaten aus dem Programmordner |
| `morgenzeitung-web.service` | Mini-Webserver, über den der Tolino die Datei lädt |
| `tests/` | Offline-Tests mit erfundenen Feeds |

**Drei Ideen, die du im Code wiederfindest:**

- **Reihum auswählen** (`auswaehlen()`): Aus jeder Quelle kommt abwechselnd ein Artikel dazu, bis
  ca. 4.600 Wörter beisammen sind. So ist jede Quelle vertreten. Die Reihenfolge in `config.toml`
  ist die Priorität.
- **Text statt Webseite** (`text_extrahieren()`): trafilatura wirft Menüs, Werbung und Kommentare
  weg und behält nur den Artikel.
- **Paywall-Filter über die Länge**: Le-Monde-Abo-Artikel liefern nur den Anfang. Alles unter
  `min_woerter` wird übersprungen, und der nächste Artikel rückt nach.

- **Stichwortfilter für den WDR** (`nur_mit`): Der allgemeine WDR-Feed deckt ganz NRW ab. Es
  kommen nur Meldungen durch, deren Titel oder Anriss eines der Stichwörter enthält (Bonn,
  Rhein-Sieg, Landtag, Landesregierung …).

## Bereiche: die „Bücher“ der Zeitung

Wie eine gedruckte Zeitung ist die Ausgabe in Teile gegliedert, z. B. *Auf einen Blick*,
*Deutschland & Welt*, *Bonn & NRW*, *Frankreich*, *Technik*, *Lange Lektüre*.

- Jede Quelle bekommt in `config.toml` ein `bereich = "…"`. Quellen mit gleichem Bereich
  stehen zusammen; die Reihenfolge ergibt sich aus der Reihenfolge in der Zeitung.
- Jeder Bereich beginnt mit einer **Trennseite**: schwarzes Band mit dem Namen (als Bild, weil
  weiße Schrift auf Schwarz per CSS nicht jeder Reader kann), Lesezeit und Inhalt des Bereichs.
  Abschalten mit `trennseiten = false`.
- Jeder Artikel trägt oben den Bereichsnamen mit schwarzem Balken – so weiß man beim Blättern
  immer, wo man ist. Im Inhaltsverzeichnis des Tolino sind die Bereiche die oberste Ebene.
- Die Top-Meldungen der SZ-Titelseite kommen als Kurzmeldungen mit Teaser nach *Auf einen
  Blick* (`als_schlagzeilen` im Abschnitt `[sz]`).

## Bilder, Bildunterschriften, Zitate

Volltext-Artikel bringen ihre Fotos mit – aus Webseiten genauso wie aus der SZ- und ZEIT-Ausgabe.

- **Bildunterschriften:** trafilatura verwirft sie, deshalb sucht `bilder.unterschrift_finden()`
  sie selbst in der Originalseite: die `<figcaption>` rund um das Bild oder ein Element mit
  „caption“, „credit“ o. Ä. im Klassennamen. Die Unterschrift zählt nicht zur Lesezeit.
- **Aufmacherbild:** Viele Seiten stellen das Hauptfoto außerhalb des Artikeltexts dar. Das
  Programm holt es über das `og:image`-Feld der Seite und setzt es an den Anfang.
- **Aufbereitung auf dem Pi:** Graustufen, 1000 px breit, einfaches JPEG – aus 3 MB werden
  ca. 50–100 KB. Eine Ausgabe wächst damit auf etwa 1–4 MB.
- **Infografiken fliegen raus:** erkannt an Wörtern wie „Grafik“, „Karte“, „Quelle:“ in der
  Unterschrift oder daran, dass im Bild nur wenige Graustufen vorkommen (Fotos haben fast immer
  20 und mehr von 64, Diagramme und Illustrationen deutlich weniger). Mit `infografiken = true` kommen sie doch mit.
- **Zitatblöcke** werden eingerückt und mit einer Linie links abgesetzt, Listen bleiben Listen.

Bilder werden erst geladen, wenn feststeht, dass ein Artikel in die Zeitung kommt. Einstellungen
im Abschnitt `[bilder]`.

## SZ und ZEIT aus den fertigen Ausgaben

Ein EPUB ist ein ZIP-Archiv voller XHTML-Dateien. `ausgabe.py` liest das Inhaltsverzeichnis
(daher kommen Titel und Ressort) und nimmt jede Datei als einen Artikel. Dann wählt es nach
denselben Regeln für beide Zeitungen, einstellbar in `[sz]` und `[zeit]`:

1. **immer:** Was jeden Tag rein soll, unabhängig von der Länge – bei der SZ die Seite Drei.
2. **Schwerpunkte:** Die meisten Plätze gehen an `ressorts_bevorzugt` (SZ: Politik, Wirtschaft;
   ZEIT: Dossier, Politik, Wirtschaft), möglichst aus verschiedenen Ressorts.
3. **Entdeckungen:** `davon_andere` Plätze für ein anderes Ressort. Es kommt das Ressort dran, das
   am längsten nicht dran war – so wechseln sich Wissen, Feuilleton, Geschichte usw. ab.
4. **Nie:** `ressorts_ausschliessen` (SZ: München, Bayern, Landkreise; ZEIT: Hamburg, Osten,
   Schweiz) und `ausschliessen` (Rätsel, Leserbriefe, Impressum …).

In `status.json` im jeweiligen Ordner steht, was schon dran war. Die ZEIT reicht so für die ganze
Woche, bei der SZ beginnt mit jeder neuen Tagesausgabe die Auswahl von vorn.

**So kommen die Ausgaben auf den Pi:**

- *ZEIT automatisch:* Den Abschnitt `[zeit.imap]` in `config.toml` ausfüllen. Das Programm schaut
  jeden Morgen nur lesend ins Postfach und holt neue `.epub`-Anhänge vom Absender `zeit.de`.
  Nimm ein App-Passwort, wenn dein Mailanbieter das anbietet, und schütze die Datei:
  `chmod 600 ~/.config/morgenzeitung/imap-passwort`.
- *Aus der Nextcloud (SZ und ZEIT):* Den Abschnitt `[sz.nextcloud]` bzw. `[zeit.nextcloud]`
  ausfüllen und die EPUBs unterwegs in die Ordner `Morgenzeitung/SZ` und `Morgenzeitung/ZEIT`
  hochladen. Das Programm fragt die Ordner jeden Morgen per WebDAV ab (nur lesend) und lädt
  neue oder geänderte EPUBs der letzten 10 Tage herunter. Für das Passwort in der Nextcloud unter
  *Einstellungen → Sicherheit* ein App-Passwort anlegen, in
  `~/.config/morgenzeitung/nextcloud-passwort` speichern und schützen:
  `chmod 600 ~/.config/morgenzeitung/nextcloud-passwort`. `benutzer` ist der Nextcloud-Benutzername
  (steht in den WebDAV-Einstellungen unten links in der Dateien-App).
- *SZ:* Der automatische Download von reader.sueddeutsche.de ist noch nicht eingebaut. Bis dahin
  die EPUB-Datei nach `~/.local/share/morgenzeitung/sz/` kopieren.
- *Von Hand:* Jede EPUB-Datei kann einfach in den passenden Ordner kopiert werden.

**Lesezeit:** `lesezeit_minuten` gilt für die Feed-Quellen; SZ und ZEIT kommen obendrauf
(`zaehlt_zur_lesezeit = false`). Mit `true` werden sie auf das Budget angerechnet, und die Feeds
füllen nur den Rest – mindestens ein Viertel bleibt aber immer für sie.

**Prüfen, wie eine echte Ausgabe zerlegt wird:**

```bash
.venv/bin/python ausgabe.py ~/.local/share/morgenzeitung/sz/DATEINAME.epub
```

Das zeigt Wortzahl, Ressort und Titel jedes erkannten Artikels. Stimmen die Ressort-Namen nicht
mit denen in `config.toml` überein (z. B. „Die Seite Drei“ statt „Seite Drei“), passt du dort die
Listen an – es genügt ein Teil des Namens.

Damit siehst du, ob Titel, Ressorts und Wortzahlen sinnvoll erkannt werden. Falls nicht, schick
mir die Ausgabe dieses Befehls (nicht das EPUB selbst), dann passe ich die Zerlegung an.

## Wo was liegt

Programm und deine Daten sind getrennt. So kannst du das Programm jederzeit mit `git pull`
aktualisieren, ohne dass deine Einstellungen oder Ausgaben angefasst werden.

| Ort | Inhalt | Wer ändert es? |
|---|---|---|
| `~/morgenzeitung/` | Programm (das git-Repo) und `.venv` | `git pull` |
| `~/.config/morgenzeitung/` | `config.toml`, `imap-passwort`, `nextcloud-passwort` | du |
| `~/.local/share/morgenzeitung/` | `ausgaben/`, `zeit/`, `morgenzeitung.log` | das Programm |

Das ist die übliche Linux-Konvention (XDG): Einstellungen unter `~/.config`, Daten unter
`~/.local/share`. Die `.gitignore` im Repo sorgt zusätzlich dafür, dass `config.toml`, Logs und
EPUBs nie aus Versehen ins Repo geraten.

## Installation auf dem Pi (einmalig, ca. 15 Minuten)

```bash
sudo apt install git python3-venv fonts-dejavu-core
git clone https://github.com/leonschwarze/morgenzeitung.git ~/morgenzeitung
cd ~/morgenzeitung
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p ~/.config/morgenzeitung
cp config.example.toml ~/.config/morgenzeitung/config.toml   # dann anpassen
.venv/bin/python -m pytest -q          # sollte "24 passed" melden
```

**Erster Lauf von Hand:**

```bash
.venv/bin/python morgenzeitung.py --nur-feeds   # Kommen die Feeds an? (schnell)
.venv/bin/python morgenzeitung.py               # Zeitung bauen
ls ~/.local/share/morgenzeitung/ausgaben/       # EPUB + index.html da?
```

Im Log steht pro Artikel ✓ mit Wortzahl oder ✗ mit Grund, am Ende die geschätzte Lesezeit.

**Webserver einrichten** (als Benutzer-Dienst, Anleitung auch oben in der Datei):

```bash
mkdir -p ~/.config/systemd/user
ln -sf ~/morgenzeitung/morgenzeitung-web.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now morgenzeitung-web
sudo loginctl enable-linger $USER    # damit der Dienst auch nach einem Neustart ohne Login läuft
hostname -I                          # zeigt die IP des Pi, z. B. 192.168.178.40
```

**Jeden Morgen automatisch:** `crontab -e` und die Zeile aus `crontab.example` einfügen.

## Aktualisieren

```bash
cd ~/morgenzeitung
git pull
.venv/bin/pip install -r requirements.txt      # nur nötig, wenn neue Pakete dazukamen
.venv/bin/python -m pytest -q
systemctl --user daemon-reload && systemctl --user restart morgenzeitung-web   # falls die .service-Datei sich geändert hat
```

Neue Optionen in `config.example.toml` übernimmst du von Hand in deine `config.toml`. Fehlt eine
Option, nimmt das Programm den Standardwert. Ein schneller Vergleich:
`diff ~/.config/morgenzeitung/config.toml config.example.toml`

## Umzug von der alten Struktur (einmalig)

Wenn `config.toml`, `ausgaben/` und `zeit/` noch im Programmordner liegen:

```bash
cd ~/morgenzeitung
sh umzug.sh                                  # verschiebt Daten, passt Pfade in config.toml an
crontab -e                                   # alte Zeile durch die aus crontab.example ersetzen
sudo systemctl disable --now morgenzeitung-web          # alten System-Dienst stoppen …
sudo rm /etc/systemd/system/morgenzeitung-web.service   # … und entfernen
sudo systemctl daemon-reload
```

Danach den Webserver wie unter *Installation* als Benutzer-Dienst einrichten. Das Lesezeichen am
Tolino bleibt gültig, weil sich Adresse und Port nicht ändern.

## Web-Ausgabe für das iPad

Parallel zum EPUB baut das Programm jeden Morgen eine Ausgabe für den Browser. Sie liegt im
selben Ordner (`ausgaben/web/<datum>/`) und wird vom vorhandenen Webserver mitgeliefert – es
ist nichts Neues einzurichten.

- **Adresse:** `http://<IP-des-Pi>:8080/web/` (Übersicht) bzw. über „Im Browser lesen“ auf der
  Download-Seite. Am iPad: Teilen → *Zum Home-Bildschirm*, dann öffnet sie sich wie eine App.
- **Aufbau:** Titelseite mit Aufmacher und allen Bereichen, ein Artikel pro Seite, unten
  Zurück/Weiter in Lesereihenfolge. Hell/Dunkel folgt dem iPad.
- **Fotos in Farbe** (`web_farbe = true` in `[bilder]`); mit `false` Graustufen wie im EPUB.
- **Kein JavaScript**, dazu eine Content-Security-Policy: Artikeltexte kommen aus dem Netz und
  können nichts ausführen. Nur im Heimnetz erreichbar, nicht ins Internet stellen.
- Abschalten: `[web] aktiv = false`. Alte Ausgaben räumt das Programm nach `aufbewahren_tage` auf.
- Scheitert die Web-Ausgabe, steht der Fehler im Log – das EPUB ist trotzdem fertig.

Nach `git pull` die neue Option aus `config.example.toml` übernehmen; ohne sie gelten die
Standardwerte (Web-Ausgabe an, Farbe an).

## Am Tolino

1. Den eingebauten Webbrowser öffnen und `http://<IP-des-Pi>:8080` aufrufen.
2. Seite als Lesezeichen speichern.
3. Morgens: Lesezeichen öffnen → „Heute laden“. Die Ausgabe landet in deiner Bibliothek.

Tipp: Gib dem Pi in der Fritzbox eine feste IP („Diesem Netzwerkgerät immer die gleiche
IPv4-Adresse zuweisen“), sonst ist das Lesezeichen irgendwann tot.

## Wenn etwas hakt

| Problem | Lösung |
|---|---|
| Eine Quelle bringt immer „Feed nicht erreichbar“ | Feed-Adresse hat sich geändert → auf der Website neue RSS-Adresse suchen, in `config.toml` eintragen |
| WDR liefert zu wenig | Stichwörter in `nur_mit` ergänzen – oder einen eigenen Rheinland-Feed suchen (siehe Übung 2) |
| ZEIT: „kopiergeschützt (DRM)“ | Diese Ausgabe lässt sich nicht zerlegen → beim Abo das DRM-freie EPUB wählen, falls angeboten |
| Zeitung zu kurz/lang | `lesezeit_minuten` oder `artikel` pro Quelle anpassen |
| Tolino findet die Seite nicht | Pi und Tolino im selben WLAN? `systemctl --user status morgenzeitung-web` |

## Übungen zum Vertiefen

1. **Wortbudget verstehen.** Setze `lesezeit_minuten = 5` und starte das Programm. Welche Quellen
   fallen weg, und warum gerade diese? Tipp: Lies `auswaehlen()`.
2. **Feed selbst finden.** Webseiten verraten ihre Feeds oft im Quelltext. Probier auf dem Pi:
   `curl -s https://www1.wdr.de/nachrichten/rheinland/index.html | grep -o 'https[^"]*\.feed' | sort -u`.
   Trag einen gefundenen Feed als eigene Quelle ein, lösche dort `nur_mit` und vergleiche mit
   `--nur-feeds`. Welche Variante bringt mehr Bonn?
3. **Test schreiben.** Ergänze in `tests/test_offline.py` einen Test, der prüft, dass ein Artikel
   mit *genau* `min_woerter` Wörtern genommen wird. Was verrät das über `<` und `<=` in
   `artikel_holen()`?
