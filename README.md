# HU Line Tracker (MÁV / Volán)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)

Home Assistant integráció, ami **egy járatszámot** (pl. `7311`, `7309`) követ **egy megállóban**: következő indulások, és ha van valós idejű adat, késés/elmaradás is.

Home Assistant custom integration that tracks one MÁV/Volán line or train number at one stop (GTFS + optional GTFS-Realtime).

## Telepítés HACS-en keresztül

1. HACS → ⋮ (jobb felső sarok) → **Custom repositories**
2. Repository: `https://github.com/YOURUSER/hu_line_tracker`, Category: **Integration**
3. Töltsd le az integrációt, indítsd újra a Home Assistantot
4. Beállítások → Eszközök és szolgáltatások → **Integráció hozzáadása** → *HU Line Tracker*

Kézi telepítés: másold a `custom_components/hu_line_tracker` mappát a `/config/custom_components/` alá.

## Beállítás

Az adat alapból a [Transitlandról](https://www.transit.land) jön (Volánbusz feed: `f-volanbusz~hu`).

1. Regisztrálj ingyen a Transitlanden, és kérj API kulcsot
2. Az integráció beállításánál add meg a kulcsot, a járatszámot és a megállót

| Mező | Leírás |
|---|---|
| Járat / vonatszám | pl. `7311`. Egyezik a route short name / route id-val, vonatszámnál a trip short name-mel is |
| Megálló | a név egy része, ékezet nélkül is (`rackeve` → `Ráckeve`) |
| Transitland API kulcs | a letöltés `feeds/{feed}/download_latest_feed_version` végpontot használja |
| Transitland feed ID | alapértelmezett: `f-volanbusz~hu` |
| GTFS zip URL / fájl | opcionális, ha ki van töltve, ez felülírja a Transitlandot (pl. `/config/gtfs/volan.zip`) |
| Realtime URL | opcionális GTFS-RT **TripUpdates** feed |
| Realtime fejléc | opcionális, `Név: érték` formátumban |

A Transitland csak akkor adja ki a feedet, ha a forrás licence engedi a terjesztést. Ha a letöltés hibára fut (401/404), a naplóban látszik az ok, és használhatsz helyi fájlt vagy a MÁV-csoport GTFS-ét (https://www.mavcsoport.hu/gtfs-igenybejelento).

Több járat/megálló: add hozzá az integrációt többször. Minden bejegyzés naponta egyszer tölti le a feedet.

## Entitások

- `Következő indulás` (időbélyeg). Az `upcoming` attribútum a következő 8 indulást tartalmazza
- `Késés` (perc)

## Lovelace példa

```yaml
type: markdown
title: 7311
content: >
  {% set s = 'sensor.7311_rackeve_kovetkezo_inditas' %}
  {% for d in state_attr(s, 'upcoming') %}
  **{{ d.time }}** {{ d.headsign }}
  {%- if d.cancelled %} ❌ elmarad{% elif d.delay_min %} (+{{ d.delay_min }} perc){% endif %}

  {% endfor %}
```

Az entitás ID-t igazítsd ahhoz, amit a HA létrehozott.

## Megjegyzések

- Az első beállításkor a rendszer végigolvassa a GTFS-t, országos feednél ez eltarthat egy ideig. Csak a kiválasztott járat sorait tartja memóriában.
- A menetrendet naponta, a valós idejű adatot percenként frissíti.
- Valós idejű forrás nélkül csak a menetrend szerinti indulásokat mutatja.

## Licenc

MIT
