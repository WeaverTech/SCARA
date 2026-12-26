# BOM — SCARA (model v25 + chwytak v3)

Stan projektu: robot w wersji v25 jest zaprojektowany, niezbudowany; część ramienia wydrukowano wcześniej. Pewność danych: **model** = bryły i siatki (także długości śrub obliczone z otworów), **raport** = opisy z etapów projektu, **założenie** = przyjęte, niesprawdzone. Niczego nie sprawdzono na częściach. Wymiary kinematyczne: [KINEMATYKA.md](KINEMATYKA.md) i [config/geometria_robota.yaml](../config/geometria_robota.yaml). Ceny z 2026-12-26.

Te same pozycje są w [bom.csv](bom.csv) (separator `;`, pusta kolumna „mam (T/N)”). Elektronika (dział D) ma oznaczenia jak w [WIRING.md](WIRING.md); silniki M1–M4 są w dziale C.

## Co kupić najpierw i co najpierw zmierzyć

| # | Zrobić | Co odblokowuje |
|---:|---|---|
| 1 | Sprawdzić, które części są już wydrukowane (płyty, mocowanie silnika Z, uchwyty krańcówek, ramię, przekładnia) | listę druku |
| 2 | Zmierzyć wtyczki silników J2 i J3 (szer. × wys. × głęb.) | pokrywę J1, komin J3, wiercenie w gotowych częściach |
| 3 | Zmierzyć łożyska oporowe (model Ø65 × 14; 51109 to 45×65×14) | zakup i przekładnię J1 |
| 4 | Kupić SCS8UU, wałki, śrubę T8 z nakrętką (otwory 11×11) | druk wózka (14 h) i oś Z |
| 5 | Kupić 6808 ×6 i paski GT2 200 mm | kontrolę kół 60T |
| 6 | Kupić rurkę M10×1, 2 niskie nakrętki, 2 podkładki | druk koła J2 |
| 7 | Kupić peszel Ø13 | próbę tulei, klipsa i uchwytu |
| 8 | Zmierzyć serwo MG90S i orczyk | druk chwytaka |
| 9 | Wybrać łączniki profili 2020 i kupić profile | ramę |
| 10 | Dobrać na częściach śruby kołnierza J1 i mocowanie M3×50 w kole J2 | montaż ramienia |

**Suma orientacyjna: 1221,96 zł** — cenę ma 12 z 111 pozycji zakupowych (bez części drukowanych i opcji). Bez wysyłki. W tym łożyska oporowe SKF 311,24 zł; bez nich 910,72 zł. To nie jest koszt robota: brakuje m.in. profili, silników, pasków, łożysk 6704, śrub i osprzętu elektrycznego.

## Lista cięcia profili 2020

| Długość [mm] | Szt. | Razem [mm] | Gdzie |
|---:|---:|---:|---|
| 500 | 4 | 2000 | słupki |
| 300 | 2 | 600 | dolne wzdłużne |
| 145 | 6 | 870 | poprzeczki dół 4, góra 2 |
| 70 | 2 | 140 | górne krótkie |
| **Razem** | **14** | **3610** | bez naddatku na rzaz |

Ze sztang 1 m potrzeba 4, z miejscem na rzaz: (500+300+145) ×2, (500+145+145+145), (500+145+70+70). Układ to obliczenie; dwa odcinki 500 nie mieszczą się w jednej sztandze 1 m z rzazem.

## A. Profile, wałki, śruba

| lp | Nazwa i parametry | Ilość | Gdzie | Źródło (pewność) | PLN/jedn. |
|---:|---|---:|---|---|---:|
| 1 | Profil aluminiowy 2020 — długość 500 mm. *cięcie pod kątem prostym* | 4 szt. | 4 słupki | spis brył: widoczne bryły V (skrypt) (model) |  |
| 2 | Profil aluminiowy 2020 — długość 300 mm. *cięcie pod kątem prostym* | 2 szt. | 2 dolne belki wzdłużne (X) | spis brył: widoczne bryły V (skrypt) (model) |  |
| 3 | Profil aluminiowy 2020 — długość 145 mm. *cięcie pod kątem prostym* | 6 szt. | 4 dolne + 2 górne poprzeczki (Y) | spis brył: widoczne bryły V (skrypt) (model) |  |
| 4 | Profil aluminiowy 2020 — długość 70 mm. *cięcie pod kątem prostym* | 2 szt. | 2 górne krótkie belki (X) | spis brył: widoczne bryły V (skrypt) (model) |  |
| 5 | Łącznik narożny do profilu 2020 — kątownik lub łącznik wewnętrzny + wkręty i nakrętki. *typ łącznika do ustalenia* | 20 kpl. | węzły ramy (dół 8, słupki 4, góra 8) | brak w modelu; liczba węzłów policzona z układu profili (założenie) |  |
| 6 | Wałek liniowy Ø8 — Ø8 h6, 500 mm, hartowany. *cena za wałek 500 mm (nierdzewny)* | 2 szt. | przednie prowadnice Z (x=40, y=-18 i -127) | spis brył: Długość:2, :4 (model) | [23,37](https://www.ebmia.pl/402-precyzyjne-walki-do-lozysk-liniowych) |
| 7 | Wałek liniowy Ø8 — Ø8, 480 mm. *uciąć z 500 mm* | 1 szt. | tylna prowadnica Z (x=-19) | spis brył: V5_Pret_tylny_480mm (model) | [23,37](https://www.ebmia.pl/402-precyzyjne-walki-do-lozysk-liniowych) |
| 8 | Śruba trapezowa T8x8 z nakrętką — T8, skok 8, 500 mm, nakrętka brązowa. *rozstaw otworów nakrętki musi być 11×11 mm (M3); sprawdzić przed zakupem* | 1 kpl. | oś Z, x=3 y=-72,5 | spis brył: V5_Sruba_T8x8_500mm (model) | [22,50](https://abc-rc.pl/pl/products/sruba-trapezowa-t8x8-500mm-nakretka-z-brazu-thsl-500-8d-8606.html) |
| 9 | Nakrętka T8x8 z kasowaniem luzu (opcja) — Ø22, 4 otwory Ø3,4 w kwadracie 11×11. *zamiast nakrętki z kompletu; otwory i długość nie porównane z modelem; cena nie wchodzi do sumy* | 1 szt. | wózek Z | model: V5_Nakretka_T8x8; kasowanie luzu wg YAML (założenie) | [8,40](https://abc-rc.pl/pl/products/nakretka-t8x8-samoregulujaca-do-sruby-trapezowej-ze-sprezyna-drukarka-3d-9747.html) |
| 10 | Sprzęgło wału 5×8 — Ø19 × 25 mm, sztywne lub elastyczne | 1 szt. | silnik Z / śruba (z 472..497) | spis brył: V5_Sprzeglo_5x8 (model) |  |
| 11 | Pierścień osadczy (zaciskowy) Ø8 — Ø15 × 6 mm z wkrętem | 2 szt. | śruba T8 pod i nad łożyskiem 608 | spis brył: 8mm shaft locking nut:1, :2 (model) |  |

## B. Łożyska

| lp | Nazwa i parametry | Ilość | Gdzie | Źródło (pewność) | PLN/jedn. |
|---:|---|---:|---|---|---:|
| 12 | Łożysko 6808-2RS — 40×52×7. *gniazda w siatkach Ø52,0 (wejście 51,8), piasty Ø40,0/39,4* | 6 szt. | 2 oś J2, 2 oś J3, 2 przekładnia J1 | spis brył: 6808 2RS:1-4 + MH-P16 Bearing:1-2 (średnice: siatki i STEP v1) (model) | [8,65](https://www.ebmia.pl/lozyska-kulkowe-zwykle/70690-lozysko-kulkowe-zwykle-61808-6808-2rs-40x52x7.html) |
| 13 | Łożysko 6704 (przekładnia) — 20×27×4. *gniazda Ø27,0* | 5 szt. | 2 wał wejściowy, 3 krzywki | spis brył: input bearing:1-2, cam bearing:1-3; wymiar ze STEP v1 i bbox (model) |  |
| 14 | Łożysko 608-2RS — 8×22×7 | 1 szt. | płyta dolna, dół śruby T8 | spis brył: V5_Lozysko_608 (model) | [9,24](https://pl.rs-online.com/web/p/products/6189957) |
| 15 | Łożysko oporowe (patrz uwaga) — model: Ø65 × 14; 51109 = 45×65×14. *SPRZECZNOŚĆ: opisy mówią „40×65”; numer 00061535 to w katalogu Motion NTN 51109 (https://www.motion.com/products/sku/00061535). Zmierzyć posiadane przed zakupem. Cena: SKF, tańsze nie sprawdzone* | 2 szt. | 1 przekładnia J1, 1 człon 1 / J2 | spis brył: 00061535:1, :2 (model) | [155,62](https://pl.rs-online.com/web/p/lozyska-kulkowe/2868561) |
| 16 | Łożysko liniowe w obudowie SCS8UU (z LM8UU) — 34×22×30, otwory M4 w 24×18. *model uproszczony (otwory Ø3,2); rozstaw 24×18 zgodny z SCS8UU* | 6 szt. | 4 na wałkach przednich, 2 na tylnym | spis brył: 8mm Mil Araba ×6 (model) | [9,60](https://abc-rc.pl/pl/menu/majsterkowanie/wyposazenie-modelarskie/lozyska-liniowe-395.html) |
| 17 | Kołek walcowy (rolka przekładni) — Ø4 × 30 | 20 szt. | przekładnia cykloidalna 20:1 | spis brył: pin:1..20; wymiar ze STEP v1 (model) |  |

## C. Napęd

| lp | Nazwa i parametry | Ilość | Gdzie | Źródło (pewność) | PLN/jedn. |
|---:|---|---:|---|---|---:|
| 18 | M1–M4: silnik krokowy NEMA17 — korpus 38–40 mm, wał Ø5 D ok. 23,5 mm, ok. 1,5–1,7 A. *JK42HS40-1704: 15,90 EUR (cena PLN niepobrana); długość wału sprawdzić w karcie* | 4 szt. | Z, J1, J2, J3 | spis brył: NEMA17 Model ×4 (korpus z siatek 38,2 + czop 2 mm) (model) | [—](https://botland.store/stepper-motors/6429-stepper-motor-jk42hs40-1704-200-steps-28v17a04nm-5904422334635.html) |
| 19 | Koło pasowe GT2 16T — otwór 5, pas 6 mm. *model: Ø13 × 15,4; porównać wysokość i położenie wieńca* | 2 szt. | silniki J2 i J3 | spis brył: V5_Kolo_silnika_16T_J2/J3 (model) | [3,50](https://abc-rc.pl/pl/products/zebatka-gt2-16-zebow-5mm-drukarka-3d-reprap-3d-cnc-6732.html) |
| 20 | Pasek zębaty GT2 zamknięty — 200 mm (100 zębów), szer. 6 mm. *kupić 1–2 zapasowe (założenie)* | 2 szt. | J2 i J3 | spis brył: V5_Pasek_200mm_J2/J3 (model) |  |

## D. Elektronika

| lp | Nazwa i parametry | Ilość | Gdzie | Źródło (pewność) | PLN/jedn. |
|---:|---|---:|---|---|---:|
| 21 | X1: gniazdo IEC C14 z wyłącznikiem i oprawką bezpiecznika — 230 V, 10 A | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 22 | F0: bezpiecznik do X1 — T3,15 A 250 V. *plus zapas* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 23 | kabel 230 V: kabel sieciowy z wtyczką — IEC C13, 3×1,0 mm² | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 24 | PS1: zasilacz impulsowy — 24 V 8,3 A (200 W), zacisk PE. *model nieznany; model na szynę; inny typ obudowy dopuszczalny* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) | [143,47](https://onninen.pl/en/product/NEXTEC-blue-24v-ip20-8-3a-200w-modular-power-supply-PB039241,631748) |
| 25 | F1: bezpiecznik z oprawką — 7,5 A, ≥ 32 V DC | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 26 | F2–F5: bezpiecznik z oprawką — 3 A, ≥ 32 V DC | 4 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 27 | F6: bezpiecznik z oprawką — 2 A, ≥ 32 V DC | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 28 | K1: przekaźnik z podstawką — cewka 24 V DC, styk NO ≥ 20 A DC. *alternatywa: dwustykowy, wtedy D2 zbędna* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 29 | D2: dioda prostownicza — 1N4007 (1 A, 1000 V). *w podtrzymaniu K1* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 30 | D3: dioda gaszeniowa cewki K1 — 1N4007. *zbędna, gdy K1 ma wbudowaną* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 31 | S1: wyłącznik awaryjny grzybkowy, ryglowany — styk NC, DC-13 ≥ prąd cewki K1 | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 32 | S2: przycisk chwilowy START — styk NO | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 33 | XP/XM: listwa zaciskowa 24 V / 0 V — XP1–XP6, XM1–XM8, ≥ 10 A. *XP6 i XM8 dla opcji hamulca* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 34 | XG: listwa mas logiki — zaciski XG0–XG8 | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 35 | A1: Arduino Mega 2560 — ATmega2560, 5 V. *cena oryginału (strona z 04.2025)* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) | [235,00](https://gotronik.pl/arduino-mega2560-rev3-oryginalne-kartapdf-9149.html) |
| 36 | G2: zasilacz wtyczkowy — 9 V DC, wtyk 5,5/2,1 mm, plus w środku. *min. 0,5 A (założenie)* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 37 | W30: kabel USB — A–B | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 38 | U1–U4: sterownik TB6600 — 9–42 V DC, 3200 imp/obr. *strona z 07.2025; zakres napięć porównać z ofertą (tytuł 9–40 V)* | 4 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) | [75,00](https://www.gotronik.pl/sterownik-silnika-krokowego-tb6600-4a-9v-40v-kartapdf-4844.html) |
| 39 | M5: serwo MG90S — 4,8–6 V. *zmierzyć przed drukiem chwytaka* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (model) | [13,90](https://abc-rc.pl/product-pol-1227-Serwo-TowerPro-MG-90S-13g-1-8kg-cm-metalowe-zebatki-micro.html) |
| 40 | G1: UBEC / przetwornica obniżająca — wejście ≥ 30 V, wyjście 5 V ≥ 2 A | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 41 | C1: kondensator elektrolityczny — 1000 µF / 10 V | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 42 | R1: rezystor — 330 Ω 0,25 W | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 43 | S_Z, S_J1, S_J2: krańcówka mikrostyk typu Ender 3 — 2 przewody, styk NC. *NC/NO zmierzyć* | 3 szt. | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 44 | XR-M1…M4: złącze pośrednie (para wtyk + gniazdo) — 4 piny, ≥ 2 A na pin, AWG24. *typ do wyboru* | 4 para | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 45 | XR-M5: złącze pośrednie (para) — 3 piny | 1 para | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 46 | XR-S_Z, S_J1, S_J2: złącze pośrednie (para) — 2 piny | 3 para | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 47 | wtyki M1–M4: wtyk do silnika — 4 żyły, typ i wymiar zmierzyć | 4 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 48 | wtyki S: wtyk do krańcówki — 2 piny | 3 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 49 | wtyk M5: złącze JR do serwa — 3 piny, raster 2,54 | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 50 | żyły fioletowy: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, fioletowy. *długość do cięcia bez zapasu na błędy* | 5,6 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 51 | żyły czerwony: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, czerwony. *długość do cięcia bez zapasu na błędy* | 5,6 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 52 | żyły pomarańczowy: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, pomarańczowy. *długość do cięcia bez zapasu na błędy* | 6,8 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 53 | żyły żółty: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, żółty. *długość do cięcia bez zapasu na błędy* | 8,2 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 54 | żyły zielony: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, zielony. *długość do cięcia bez zapasu na błędy* | 1,8 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 55 | żyły jasnozielony: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, jasnozielony. *długość do cięcia bez zapasu na błędy* | 2,9 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 56 | żyły turkusowy: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, turkusowy. *długość do cięcia bez zapasu na błędy* | 3,5 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 57 | żyły niebieski: przewód AWG24 19×0,127, PTFE lub ETFE — OD ≤ 1,15 mm, niebieski. *długość do cięcia bez zapasu na błędy* | 6,75 m | elektryka | WIRING.md, materiały elektryczne (model) |  |
| 58 | W01–W03: przewód 230 V — 3×1,0 mm². *długość wg skrzynki; długość: brak* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 59 | W04: przewód PE żółto-zielony — 1,5 mm². *długość wg skrzynki; długość: brak* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 60 | W05, W06, W12, W13: przewód 24 V — 1,0 mm², czerwony i czarny. *długość wg skrzynki; długość: brak* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 61 | W17–W28: przewód 24 V — 0,75 mm², czerwony i czarny. *długość wg skrzynki; długość: brak* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 62 | W07–W11, W14–W16, W47, W48: przewód sterujący — 0,5 mm². *długość wg skrzynki; W84 osobno 0,75 mm²* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 63 | W84: przewód masy UBEC–XG — 0,75 mm², czarny. *długość wg skrzynki; długość: brak* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 64 | W31–W46: przewód sygnałowy — 0,25 mm². *długość wg skrzynki; długość: brak* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 65 | końcówki: tulejki, widełki, konektory 6,3, oczko M5 — 0,25–1,5 mm² | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 66 | opis: koszulki termokurczliwe i oznaczniki żył — pod OD 1,1 mm. *A+, A−, B+, B−* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 67 | obudowa: skrzynka sterownicza zamykana z dławnicami — mieści PS1, 4× TB6600, A1, K1. *wymiary: brak* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 68 | OPCJA Y1: silnik Z z hamulcem sprężynowym — 24 V, 0,25 Nm, 5 W. *zastępuje M1* | 1 szt. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 69 | OPCJA D1: dioda + TVS na cewce hamulca — dobrać do cewki | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 70 | OPCJA W91–W92: przewód do hamulca — 0,5 mm². *trasa poza modelem* | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |
| 71 | OPCJA filtr: rezystory 4,7 kΩ i 1 kΩ, kondensator 100 nF — po jednym na krańcówkę | 1 kpl. | elektryka | WIRING.md, materiały elektryczne (założenie) |  |

## E. Prowadzenie przewodów

| lp | Nazwa i parametry | Ilość | Gdzie | Źródło (pewność) | PLN/jedn. |
|---:|---|---:|---|---|---:|
| 72 | Peszel — Ø13 zewn. / 9,9 wewn.. *uciąć po przymiarce* | 0,3 m | wózek → oś J1 | siatka KAB_peszel_J1 (ok. 160 mm z objętości) (model) |  |
| 73 | Prowadnik łańcuchowy (druk) — MakerWorld 209062, 55°, 15 ogniw + 2 zapasowe. *nie jest w plikach STL projektu: https://makerworld.com/en/models/209062* | 17 ogniw | słupek przy wózku | instrukcja druku; raport 08 (raport) |  |
| 74 | Rurka gwintowana M10×1 — stal, otwór 6,5 mm, kupić 100 mm, skrócić do 96. *fazować otwór 0,5 mm* | 1 szt. | oś J2 (zamiast śruby M8) | instrukcja projektu; raport 10 (raport) |  |
| 75 | Nakrętka M10×1 niska — klucz 14, wysokość 4. *zwykła M10 ma skok 1,5 i nie pasuje* | 2 szt. | oś J2 | instrukcja projektu; spis brył KAB_nak_*_J2 (model) |  |
| 76 | Podkładka 10,5/18 — grubość 1,2 | 2 szt. | oś J2 | instrukcja projektu; spis brył KAB_pod_*_J2 (model) |  |
| 77 | Klej (kropla) — do PETG | 1 op. | nakładka M8, klipsy członu 2, listwy | instrukcja projektu; raport 08 (raport) |  |

## F. Śruby, nakrętki, wkładki

| lp | Nazwa i parametry | Ilość | Gdzie | Źródło (pewność) | PLN/jedn. |
|---:|---|---:|---|---|---:|
| 78 | Śruba M4×12 walcowa — ISO 4762. *długość obliczona: ścianka 5,5 + gwint bloku; głębokość gwintu bloku niesprawdzona* | 16 szt. | wózek → 4 przednie SCS8UU | otwory w siatkach modelu (model) |  |
| 79 | Śruba M4×30 walcowa — ISO 4762. *ścianka 22,5 mm; łeb w głębi wózka* | 8 szt. | wózek → 2 tylne SCS8UU | otwory w siatkach modelu (model) |  |
| 80 | Śruba M3×8 walcowa — ISO 4762. *M3×10 jeśli kołnierz nakrętki grubszy* | 4 szt. | nakrętka T8 → wózek (we wkładki) | otwory w siatkach modelu (model) |  |
| 81 | Śruba M3×10 — ISO 4762. *M3×8 lub ×10* | 2 szt. | uchwyt krańcówki J1 (we wkładki) | otwory w siatkach modelu (założenie) |  |
| 82 | Śruba M3×10 — ISO 4762. *długość dobrana w modelu* | 2 szt. | uchwyt prowadnika ruchomy → wózek (we wkładki) | raport 08: KAB_sruba_uchwyt_ruchomy (raport) |  |
| 83 | Śruba M3×8 walcowa — ISO 4762, łeb w pogłębieniu Ø6,6. *ścianka 3,5 mm* | 4 szt. | silnik Z → płyta mocowania | otwory w siatkach modelu (model) |  |
| 84 | Śruba M3×30 niski łeb — ASME B18.3.1M | 4 szt. | przekładnia J1 | spis brył modelu (model) |  |
| 85 | Śruba M3×12 niski łeb. *wkręcenie w silnik ok. 4 mm* | 4 szt. | silnik J1 → obudowa górna | spis brył modelu (model) |  |
| 86 | Śruba M3×32 niski łeb. *handlowo M3×35 i skrócić, jeśli brak 32* | 4 szt. | wał wyjściowy / Komponent14 | spis brył modelu (model) |  |
| 87 | Nakrętka M3 — ISO 4032 | 8 szt. | przekładnia J1 | spis brył modelu (model) |  |
| 88 | Śruba M4×50 niski łeb | 3 szt. | przekładnia → wózek | spis brył: 4 szt. minus 1 zastąpiona M4×55 (raport 08) (model) |  |
| 89 | Śruba M4×55 niski łeb | 1 szt. | przekładnia → wózek + uchwyt peszla | raport 08: KAB_sruba_M4 (raport) |  |
| 90 | Nakrętka M4 — samohamowna lub zwykła | 4 szt. | pod śrubami przekładni → wózek | brak w modelu; otwory przelotowe Ø4,2 (założenie) |  |
| 91 | Śruba M8×100 sześciokątna — klucz 13. *w renderach projektu jako M8/M8t/M8n* | 1 szt. | oś J1 | raport 03 (raport) |  |
| 92 | Nakrętka M8 samohamowna — ISO 7040 | 1 szt. | oś J1 | raport 03 (raport) |  |
| 93 | Podkładka M8. *pod łbem (gniazdo 6-kąt) nie ma na nią miejsca* | 1 szt. | oś J1, tylko pod nakrętką | raport 03 (raport) |  |
| 94 | Śruba kołnierza J1 — do ustalenia — otwory Ø5,2/6,2 na R12,5, ścisk ok. 92,7 mm; w wale Ø4,4. *kandydat M4×100 z nakrętką, niepotwierdzony* | 4 szt. | oś J1: wał wyjściowy → człon 1 | brak w modelu — do ustalenia (otwory w siatkach modelu) (założenie) |  |
| 95 | Śruba M3×50 niski łeb. *w kole J2 ślepe otwory Ø3,6 bez gniazda nakrętki — gwintowanie do ustalenia* | 4 szt. | kołnierz J2 (od dołu) | spis brył modelu (model) |  |
| 96 | Śruba M3×30 walcowa. *ścisk 27,9 mm* | 2 szt. | skręcenie członu 1: (119;-72,5), (323;-72,5) | otwory w siatkach modelu (model) |  |
| 97 | Śruba M3×45 walcowa. *2 z nich (y=-104,5) idą też przez uchwyt krańcówki J2 — prawdopodobnie potrzeba M3×50; sprawdzić na części* | 4 szt. | człon 1: listwy + pokrywy J1/J2 | raport 08: KAB_sruba_listwy (raport) |  |
| 98 | Śruba M3×30 walcowa | 2 szt. | skręcenie członu 2: (259;-72,5), (463;-72,5) | otwory w siatkach modelu (model) |  |
| 99 | Śruba M3×35…45 — długość do ustalenia. *model ma tam 2×M3×10 taca, 2×M3×10 pokrywa J3, M3×8 komin w osi śrub przelotowych — nie mają w co się wkręcić* | 4 szt. | człon 2: komin, taca, pokrywa J3, kołek krańcówki J2 | otwory w siatkach modelu; raport 08 (założenie) |  |
| 100 | Nakrętka M3 — zwykła lub samohamowna. *nakrętek nie ma w modelu* | 12 szt. | skręcenie członów 1 i 2 (6+6) | otwory w siatkach modelu (założenie) |  |
| 101 | Śruba M3×30. *wkręcenie w silnik ok. 3 mm; podkładki zalecane (założenie)* | 8 szt. | silniki J2 i J3 w fasolkach AX2/AX3_BTM | otwory w siatkach modelu (model) |  |
| 102 | Wkładka gwintowana M3 — otwór Ø4,0; dł. 5 mm (gniazda 6–8 mm) | 8 szt. | wózek: nakrętka T8 4, uchwyt J1 2, uchwyt prowadnika 2 | otwory w siatkach modelu; raport 08 (model) |  |
| 103 | Śruba M4×25 + nakrętka samohamowna M4. *otwory Ø4,2 przez uszy 8+2+8 mm; śrub nie ma w modelu* | 6 szt. | obejmy wałków (3 na płytę) | otwory w siatkach modelu (założenie) |  |
| 104 | Śruba M5×14 + nakrętka teowa M5 — seria 20, rowek 6 | 4 szt. | mocowanie silnika Z → profile górne | otwory w siatkach modelu (model) |  |
| 105 | Śruba M5×16 + nakrętka teowa M5 | 8 szt. | płyta dolna 4, płyta górna 4 | otwory w siatkach modelu (model) |  |
| 106 | Śruba M5×10 + nakrętka teowa M5 | 8 szt. | stopki → profile (2 na stopkę) | otwory w siatkach modelu; raport 04 (model) |  |
| 107 | Śruba M5×10 + nakrętka teowa M5 | 1 szt. | uchwyt prowadnika stały → słupek | raport 08: KAB_sruba_M5 (raport) |  |
| 108 | Śruba M5×8 + nakrętka teowa + podkładka ząbkowana | 1 szt. | PE ramy | WIRING.md (PE ramy, W04) (założenie) |  |
| 109 | Śruba/wkręt M6 do stołu (opcja) — otwór Ø6,4; długość wg blatu. *grubość blatu nieznana* | 8 szt. | stopki → stół | raport 04 (raport) |  |
| 110 | Mocowanie krańcówek — do ustalenia — M2,5 / wkręty; uchwyt J2 ma otwory Ø2,6 | 6 szt. | krańcówki Z, J1, J2 (po 2) | brak w modelu — do ustalenia (założenie) |  |
| 111 | Wkładka gwintowana M3 (chwytak) — dł. 6; 4 w kole J3 maks. 7, w wózkach maks. 5 | 14 szt. | koło J3 4, korpus 2, pokrywa 4, wózki szczęk 4 | raport chwytaka (raport) |  |
| 112 | Śruba M3×10 (chwytak) | 6 szt. | kołnierz → koło J3 (4), stopki → korpus (2) | raport chwytaka (raport) |  |
| 113 | Śruba M3×8 stożkowa (chwytak) | 4 szt. | pokrywa | raport chwytaka (raport) |  |
| 114 | Śruba M3×6 walcowa (chwytak) | 4 szt. | palce → wózki | raport chwytaka (raport) |  |
| 115 | Wkręt samogwintujący M2×8 (chwytak) | 2 szt. | uszy serwa | raport chwytaka (raport) |  |
| 116 | Śruba orczyka M2/M2,5 (chwytak) — o 1,2 mm dłuższa od oryginalnej | 1 szt. | zębatka na serwie | raport chwytaka (raport) |  |
| 117 | Podkładka 2 mm pod uszy serwa (chwytak) — grubość 2 mm. *do zrobienia lub kupienia* | 2 szt. | serwo w korpusie chwytaka | raport chwytaka; brak bryły w modelu (raport) |  |

## G. Części drukowane

| lp | Część | Szt. | Plik | Materiał i ustawienia | Masa/szt. | Czas/szt. | Stan |
|---:|---|---:|---|---|---:|---:|---|
| 118 | V5 Wozek Z | 1 | 01_V5_Wozek_Z.stl | PETG, 5 ścian, 30% | 355,5 g | 14 h 19 min | do druku. użyć naprawionego, szczelnego pliku (domknięte 4 szczeliny ok. 0,02 mm, objętość bez zmian) |
| 119 | V5 Stopka stolu x4 | 4 | 02_V5_Stopka_stolu_x4.stl | PETG, 5 ścian, 30% | 21,7 g | 1 h 01 min | do druku |
| 120 | V5 Kolo J2 60T | 1 | 03_V5_Kolo_J2_60T.stl | PETG, 5 ścian, 30% | 36,9 g | 2 h 10 min | do druku |
| 121 | V5 Kolo J3 60T | 1 | 04_V5_Kolo_J3_60T.stl | PETG, 5 ścian, 30% | 36,6 g | 2 h 11 min | do druku |
| 122 | Listwa czlon1 lewa | 1 | 05_Listwa_czlon1_lewa.stl | PETG, 5 ścian, 30% | 8,3 g | 22 min | do druku |
| 123 | Listwa czlon1 prawa | 1 | 06_Listwa_czlon1_prawa.stl | PETG, 5 ścian, 30% | 8,4 g | 22 min | do druku |
| 124 | Uchwyt peszla | 1 | 07_Uchwyt_peszla.stl | PETG, 5 ścian, 30% | 7,5 g | 28 min | do druku |
| 125 | Tuleja peszla | 1 | 08_Tuleja_peszla.stl | PETG, 5 ścian, 30% | 0,5 g | 3 min | do druku |
| 126 | Klips peszla | 1 | 09_Klips_peszla.stl | PETG, 5 ścian, 30% | 0,2 g | 1 min | do druku |
| 127 | Pokrywa J2 | 1 | 10_Pokrywa_J2.stl | PETG, 5 ścian, 30% | 9,3 g | 22 min | do druku |
| 128 | Pokrywa J3 | 1 | 11_Pokrywa_J3.stl | PETG, 5 ścian, 30% | 12,3 g | 26 min | do druku |
| 129 | Taca czlon2 | 1 | 12_Taca_czlon2.stl | PETG, 5 ścian, 30% | 17,3 g | 34 min | do druku |
| 130 | Klips czlon2 x2 | 2 | 13_Klips_czlon2_x2.stl | PETG, 5 ścian, 30% | 0,1 g | 2 min | do druku |
| 131 | Nakladka sruby J1 | 1 | 14_Nakladka_sruby_J1.stl | PETG, 5 ścian, 30% | 0,2 g | 1 min | do druku |
| 132 | Płyta dolna | 1 | 15_Plyta_dolna.stl | PETG, 5 ścian, 30% | 134,7 g | 7 h 01 min | do druku, chyba że już wydrukowane (nie wiadomo) |
| 133 | Płyta górna | 1 | 16_Plyta_gorna.stl | PETG, 5 ścian, 30% | 128,8 g | 6 h 14 min | do druku, chyba że już wydrukowane (nie wiadomo) |
| 134 | Mocowanie silnika Z | 1 | 17_Mocowanie_silnika_Z.stl | PETG, 5 ścian, 30% | 53,6 g | 2 h 42 min | do druku, chyba że już wydrukowane (nie wiadomo) |
| 135 | Uchwyt krańcówki J1 | 1 | 18_Uchwyt_krancowki_J1.stl | PETG, 5 ścian, 30% | 10,5 g | 46 min | do druku, chyba że już wydrukowane (nie wiadomo). mała podstawa 156 mm² przy wys. 61 mm: włączyć brim |
| 136 | Uchwyt krańcówki J2 | 1 | 19_Uchwyt_krancowki_J2.stl | PETG, 5 ścian, 30% | 5,8 g | 20 min | do druku, chyba że już wydrukowane (nie wiadomo) |
| 137 | Kołek krańcówki J2 | 1 | 20_Kolek_krancowki_J2.stl | PETG, 5 ścian, 30% | 0,7 g | 8 min | do druku, chyba że już wydrukowane (nie wiadomo) |
| 138 | Kołnierz-przedłużka (chwytak) | 1 | C1_Chwytak_kolnierz.stl | PETG, 4 ściany | 21,3 g | 1 h 05 min | do druku po pomiarze serwa |
| 139 | Korpus (chwytak) | 1 | C2_Chwytak_korpus.stl | PETG, 4 ściany | 28,3 g | 1 h 19 min | do druku po pomiarze serwa |
| 140 | Pokrywa (chwytak) | 1 | C3_Chwytak_pokrywa.stl | PETG, 4 ściany | 9,0 g | 25 min | do druku po pomiarze serwa |
| 141 | Zębatka serwa (chwytak) | 1 | C4_Chwytak_zebatka.stl | PETG, 4 ściany | 1,6 g | 14 min | do druku po pomiarze serwa |
| 142 | Wózek szczęki (chwytak) | 2 | C5_Chwytak_wozek_szczeki_x2.stl | PETG, 4 ściany | 4,0 g | 17 min | do druku po pomiarze serwa |
| 143 | Palec (chwytak) | 2 | C6_Chwytak_palec_x2.stl | PETG, 4 ściany | 7,5 g | 49 min | do druku po pomiarze serwa |
| 144 | Nakładka palca (chwytak) | 2 | C7_Chwytak_nakladka_TPU_x2.stl | TPU | 0,6 g | 4 min | do druku po pomiarze serwa |
| 145 | AX2_BTM | 1 | — | materiał i ustawienia nieznane | ok. 64 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 146 | AX2_TOP | 1 | — | materiał i ustawienia nieznane | ok. 41 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 147 | AX2_CVR | 1 | — | materiał i ustawienia nieznane | ok. 73 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 148 | Komponent13 | 1 | — | materiał i ustawienia nieznane | ok. 22 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 149 | Komponent14 | 1 | — | materiał i ustawienia nieznane | ok. 8 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 150 | Docisk_J1 | 1 | — | materiał i ustawienia nieznane | ok. 5 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 151 | AX3_BTM | 1 | — | materiał i ustawienia nieznane | ok. 65 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 152 | AX3_TOP | 1 | — | materiał i ustawienia nieznane | ok. 42 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 153 | AX3_CVR | 1 | — | materiał i ustawienia nieznane | ok. 73 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 154 | Docisk_J2 | 1 | — | materiał i ustawienia nieznane | ok. 5 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 155 | obudowa przekładni dolna | 1 | — | materiał i ustawienia nieznane | ok. 44 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 156 | obudowa przekładni górna | 1 | — | materiał i ustawienia nieznane | ok. 48 g (szacunek) | — | wydrukowane wcześniej (według Macieja) |
| 157 | wał wejściowy przekładni (połówki) | 2 | — | materiał i ustawienia nieznane | brak | — | wydrukowane wcześniej (według Macieja). stan potwierdzić |
| 158 | krzywka a-b i a-c | 2 | — | materiał i ustawienia nieznane | brak | — | wydrukowane wcześniej (według Macieja). stan potwierdzić |
| 159 | tarcze ring a/b/c | 3 | — | materiał i ustawienia nieznane | brak | — | wydrukowane wcześniej (według Macieja). stan potwierdzić |
| 160 | wał wyjściowy przekładni (2 części) | 2 | — | materiał i ustawienia nieznane | brak | — | wydrukowane wcześniej (według Macieja). stan potwierdzić |
| 161 | słupek dystansowy 20 mm (standoff) | 8 | — | materiał i ustawienia nieznane | brak | — | wydrukowane wcześniej (według Macieja). stan potwierdzić; słupki mogą być kupne |
| 162 | Dystans_Osi | 1 | — | materiał i ustawienia nieznane | brak | — | wydrukowane wcześniej (według Macieja). stan potwierdzić |
| 163 | Pokrywa J1 | 1 | powstanie po pomiarze | PETG | brak | — | czeka na pomiar |
| 164 | Komin J3 | 1 | powstanie po pomiarze | PETG | brak | — | czeka na pomiar |
| 165 | Uchwyt prowadnika stały | 1 | powstanie po pomiarze | PETG | brak | — | czeka na pomiar |
| 166 | Uchwyt prowadnika ruchomy | 1 | powstanie po pomiarze | PETG | brak | — | czeka na pomiar |

Ceny pobrane 2026-12-26; strony części sklepów mają starsze daty (w uwagach).

## Kontrole zgodności

Wszystko poniżej to geometria z modelu i obliczenia; nic nie sprawdzono na częściach.

**Pasek GT2 200 mm (J2, J3)**
- Rozstaw osi w modelu 60,3 mm (silniki x=230,63 / 370,63; osie 290,93 / 430,93).
- Średnice podziałowe: 16T = 10,19 mm, 60T = 38,20 mm. L = 2C + π/2·(D+d) + (D−d)²/(4C) = 199,86 mm.
- Dla L = 200,0 wychodzi C = 60,37 mm: pasek 200 mm pasuje, do pozycji z modelu zostaje 0,07 mm.
- Fasolki w AX2/AX3_BTM pozwalają na C ok. 57,9–69,9 mm. Zakładanie: ok. 2,4 mm luzu względem 60,37; naciąg w stronę dłuższą ma do 9,5 mm zapasu. Wystarcza z dużym zapasem.
- Droga paska do ścianek w modelu: 1,62–1,64 mm (raport 02).

**Śruba T8 i wałki a skok Z (−107…164, ogranicznik 165)**
- Bloki SCS8UU przy Z=0: z 145–175 i 255–285. Przy Z=−104 dół = 41 mm; przy Z=+164 góra = 449 mm; spód płyty górnej 450 mm. Góra: 1 mm luzu w modelu.
- Przy Z=−107 dół bloku = 38 mm (poniżej 41); wysokość obejm płyty dolnej 44 mm. Raporty nie zgłaszają kolizji; sprawdzić przy montażu.
- Wałki przednie 0–500 i tylny 0–480 obejmują cały zakres. Wałki przednie wystają 20 mm ponad płytę górną.
- Nakrętka T8: przy Z=−104 dół 37,5 mm, pierścień pod nią kończy się na 16,5 mm. Góra nakrętki przy Z=164: 320,5 mm; śruba sięga 484,5 mm. Długość 500 mm wystarcza.
- Sprzęgło (z 472–497): śruba wchodzi 12,5 mm, wał silnika 12,4 mm.

**Łożyska a gniazda (siatki)**
| Łożysko | Ø zewn. / gniazdo | Uwaga |
|---|---|---|
| 6808 | 52 / 52,0 (wejście 51,8) | piasty kół 40,0 / 39,4 |
| 6704 | 27 / 27,0 | przekładnia |
| 608 | 22 / 22 | tylko w płycie dolnej; u góry śruby łożyska nie ma |
| oporowe | 65 / brak rowka ustalającego Ø65 | w otworze tylko docisk Ø35; centrowanie nie wynika z modelu |

**Śruby a otwory**
| Połączenie | Otwory | Śruby w BOM | Stan |
|---|---:|---:|---|
| SCS8UU → wózek | 24 | 24× M4 | zgodne |
| nakrętka T8 | 4 | 4× M3 | zgodne |
| silnik Z → mocowanie | 4 | 4× M3 | zgodne |
| płyty i mocowanie → profile | 12 | 12× M5 | zgodne |
| stopki | 8 M5 + 8 M6 | 8 M5 (M6 opcja) | zgodne |
| obejmy wałków | 6 | 6× M4 | śrub brak w modelu |
| przekładnia → wózek | 4 | 3× M4×50 + 1× M4×55 | nakrętek brak w modelu; w 4 słupkach dystansowych otwór Ø3,3 (STEP v1) — M4 nie przejdzie bez rozwiercenia |
| kołnierz J1 | 4 | brak | śrub brak w modelu |
| kołnierz J2 | 4 (Ø3,6 ślepe 10,1 mm w kole) | 4× M3×50 | brak gwintu/nakrętki w modelu |
| skręcenie członu 1 / 2 | 6 + 6 | 12 | długości przy krańcówce J2, kominie, tacy i pokrywie J3 do ustalenia |


## Sumy druku (PrusaSlicer, z podporami)

| Grupa | Szt. | Masa [g] | Czas |
|---|---:|---:|---|
| pliki 01–14 | 18 | 580 | 25 h 28 min |
| płyty i uchwyty 15–20 | 6 | 334 | 17 h 11 min |
| chwytak C1–C7 | 10 | 84 | 5 h 23 min |
| **razem** | **34** | **999** | **48 h 02 min** |