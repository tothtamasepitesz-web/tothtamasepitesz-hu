# Blogcikk-közzétevő

A `_cikkek/` mappába tett Markdown-fájlból keresőoptimalizált cikkoldal készül,
és magától frissül a blog lista, a `sitemap.xml`, az `llms.txt` és a `feed.xml`.

## Új cikk közzététele

1. Hozzon létre egy fájlt: `_cikkek/a-cikk-url-je.md` (ékezet nélkül, kötőjelekkel —
   ez lesz az oldal címe: `tothtamasepitesz.hu/a-cikk-url-je/`).
2. Töltse ki a fejlécet és írja meg a cikket (minta lent).
3. Töltse fel a `main` ágra (GitHubon: *Add file → Create new file → Commit*).

A feltöltés után a GitHub Actions ellenőrzi a cikket, legenerálja az oldalt,
FTP-n feltölti a tárhelyre, és értesíti a keresőket. Ha a cikk hibás, **semmi
nem kerül ki**, az Actions fülön pedig magyarul olvasható, mit kell javítani.

## Időzítés

A `date` mező a megjelenés napja. Jövőbeli dátumú cikk a tárolóban várakozik,
és a megadott napon reggel magától megjelenik (napi ütemezett futás). Így több
cikk előre megírható, és hetente egy kerül ki — a keresők a rendszeresen
frissülő oldalt gyakrabban járják be.

## A cikkfájl formátuma

```
---
title: A cikk főcíme (H1)
seo_title: Rövidebb cím a keresőnek, legfeljebb 60 karakter (elhagyható)
description: 110–160 karakteres leírás; ez jelenik meg a találati listában.
date: 2027-02-05
category: Tanácsok
keyword: fő kulcsszó
image: /images/projects/valami.webp
image_alt: A kép tartalmának leírása
excerpt: Egy-két mondat a blog lista kártyájára.
related: /regi-cikk-mappaja/, /masik-regi-cikk/
---

Bevezető bekezdés, benne a **fő kulcsszó**.

## Első alcím

Szöveg, [belső hivatkozás](/szolgaltatasok.html), felsorolás, táblázat.

## Gyakori kérdések

### Első kérdés?
Válasz.

### Második kérdés?
Válasz.
```

A `## Gyakori kérdések` szakaszból lenyitható GYIK-blokk és a keresők számára
FAQ-jelölés készül. A cikk utolsó módosításának napja magától bekerül a
sitemapbe és az oldalra („Frissítve: …”).

## Mit ellenőriz feltöltés előtt

| Hiba (megállítja a közzétételt) | Figyelmeztetés |
|---|---|
| cím 60 karakternél hosszabb | kulcsszó nincs a leírásban |
| leírás nem 110–160 karakter | kulcsszó nincs az URL-ben |
| a fő kulcsszó nincs a címben | kulcsszó nincs az első bekezdésben |
| 600 szónál rövidebb cikk | kulcsszó egyik alcímben sincs |
| 3-nál kevesebb alcím vagy GYIK-kérdés | nagyon rövid GYIK-válasz |
| 3-nál kevesebb belső hivatkozás | 60 karakternél hosszabb URL |
| hibás vagy később megjelenő cikkre mutató belső hivatkozás | |
| hiányzó kép vagy alt szöveg | |

## Mit készít el magától

- az oldal `<title>`, leírás, canonical, Open Graph adatok;
- strukturált adatok: `BlogPosting`, `BreadcrumbList`, `FAQPage`;
- tartalomjegyzék horgonyokkal, kapcsolódó cikkek blokkja;
- blog kártya, `sitemap.xml` bejegyzés pontos `lastmod` dátummal, `llms.txt`, RSS;
- IndexNow értesítés (Bing, Seznam, Yandex, Naver). A Google nem használja az
  IndexNow-t: ott a sitemap `lastmod` a jelzés, a sitemapet a Search Console-ban
  egyszer kell beküldeni.

## Cikk módosítása, visszavonása

- Módosítás: szerkessze a `.md` fájlt — az oldal újragenerálódik.
- Visszavonás: törölje a `.md` fájlt — az oldal, a kártya és a sitemap-bejegyzés eltűnik.
- A cikk mappájában lévő `index.html` generált fájl; kézzel ne szerkessze.

## Helyi futtatás (nem kötelező)

```
pip install -r tools/requirements.txt
python tools/publish.py --check        # csak ellenőrzés
python tools/publish.py --date 2027-02-05   # előnézet egy későbbi napra
```
