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

| Mező | Leírás |
|---|---|
| GTFS zip | URL vagy helyi fájl, pl. `/config/gtfs/volan.zip`. A MÁV-csoport a GTFS-t igénylőlapon adja ki: https://www.mavcsoport.hu/gtfs-igenybejelento |
| Járat / vonatszám | pl. `7311`. Egyezik a route short name / route id-val, vonatszámnál a trip short name-mel is |
| Megálló | a név egy része, ékezet nélkül is (`rackeve` → `Ráckeve`) |
| Realtime URL | opcionális GTFS-RT **TripUpdates** feed |
| Realtime fejléc | opcionális, `Név: érték` formátumban (pl. API kulcs) |

Több járat/megálló: add hozzá az integrációt többször.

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
