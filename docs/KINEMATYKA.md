# Kinematyka SCARA – dane dla agenta od software

Stan: 2026-12-26. Model Fusion SCARA_FRAME_V3 v25 + SCARA_Chwytak v3, YAML wersja 5, firmware 2.5. **Robot nie jest zbudowany; wszystko to model lub obliczenie, zero pomiarów na sprzęcie.**

| Plik | Zawartość |
|---|---|
| [`../config/geometria_robota.yaml`](../config/geometria_robota.yaml) | źródło liczb; sekcje `kinematyka` i `masy` (wersja 5) |
| [`../config/wektory_testowe.json`](../config/wektory_testowe.json) | 32 wektory FK i 38 przypadków IK, sprawdzane w `tests/firmware/test_dokumentacja.py` |

Osie i wysokości zmierzono z siatek wyeksportowanych z Fusion (dopasowanie okręgów do gniazd łożysk, czopów i kół), niezależnie od wartości wpisanych w YAML. Długość L1 i położenie osi sprawdzono drugim, osobnym skryptem: różnica poniżej 0,01 mm.

![Wymiary](img/rys_wymiary.svg)

## 1. Układy i konwencje

- **Baza B:** początek na osi J1, z = 0 modelu (spód słupków). X od kolumny w stronę ramienia, Y w lewo, Z w górę.
- **Stół S:** punkt blatu pod osią J1: `x_S = x_B`, `y_S = y_B`, `z_S = z_B + 20` (blat z = −20, spód stopek).
- **J1, J2:** dodatnio przeciwnie do zegara (CCW) z góry, `J2_fw = −J2_model`. J2 jest względne (względem członu 1).
- **J3 (TOOL):** w firmware to kąt osi względem członu 2; `MOVE … T` ustawia go wprost, **bez kompensacji J1+J2** (`commandMove` w `main.ino`). `MOVE … P` (od firmware 2.6) zadaje orientację `phi`, a J3 liczy firmware. CCW dodatnio przyjmują `sim/kinematics.py` i panel. Kierunek silnika niesprawdzony.
- **Orientacja:** `phi = J1 + J2 + J3`; kierunek ruchu szczęk = `phi + 90°` (przy J3 = 0, J1 = J2 = 0 wzdłuż Y).
- **Z:** przesunięcie względem pozycji 0 modelu; limity programowe −104 … 162 mm.
- **E1 / elbowUp:** J2 ≥ 0 (łokieć po prawej stronie linii baza–TCP). E0: J2 ≤ 0.

Wysokość w stole ↔ Z firmware: kołnierz `Z = z_S − 227,35`; koniec palców chwytaka `Z = z_S − 112,35`; środek nakładek `Z = z_S − 127,35`.

## 2. Zmierzone z siatek a YAML (wersja 4) i config.h

Okrąg LSQ na wierzchołkach gładkich walcowych płatów; rms dopasowań ≤ 0,0016 mm (dokładność siatki, nie wydruku). Pochylenie osi: najwyżej 0,0145° (J1, strona wózka), pozostałe < 0,002°.

| Wielkość | Zmierzone | YAML v4 | config.h | Różnica (zm. − YAML) | Punkty |
|---|---|---|---|---|---|
| L1 (J1→J2) | 139,928 | 139,93 | 139,930 | −0,002 | 260 + 384 |
| L2 (J2→J3) | 140,000 | 140,00 | 140,000 | 0,000 | 724 + 384 |
| J1 → śruba T8 | 148,000 | 148,0 | 148,0 | 0,000 | 964 |
| J1 → wałki przednie, w X | 111,001 (Y ±54,500; promień 123,66) | 111,0 | – | +0,001 | 76 + 76 |
| J1 → wałek tylny | 170,000 | 170,0 (z pozycji) | – | 0,000 | 134 |
| Kołnierz narzędzia | 4 gniazda Ø4×7, R 14,000, ±45°/±135° | 4×M3 R14, 45° | – | 0,000 | 2880 |
| Spód koła J3 przy Z=0 | 207,35 | 207,35 | – | 0,00 | bbox |
| TCP chwytaka (koniec palców) | 92,35 (115,0 pod kołnierzem) | 92,35 | – | 0,00 | bbox |
| Kolumna (słupki) x, y od J1 | −181…−71, ±92,5 | to samo | – | 0 | spis brył |
| Cała podstawa (profile) | x −261…+39, ±92,5, z −20…500 | brak | – | – | spis brył |
| Stopki | x −256…+34, ±132,5, z −20…0 | brak | – | – | siatka |
| Obudowa przekładni J1 | 164 × 68 (x −130…+34, y ±34) | `promien_…` 80 | – | **niezgodne** | siatka |
| Wózek | z 145…285 przy Z=0 | 145…285 | – | 0 | siatka |

**Rozbieżności w samym modelu** (poniżej tolerancji druku, ale istnieją):
- Otwory przy J1 w `AX2_TOP` i `Docisk_J1` są 0,158 mm w bok (Y) od `AX2_BTM`, `Komponent13/14` i obudowy przekładni.
- Oś J2: gniazda 6808 (człon 1) w (290,928; −72,594), czopy koła J2 (człon 2) w Y = −72,631, docisk J2 w (291,000; −72,658), otwór wewnętrzny koła J2 w (290,930; −72,500) – do 0,13 mm od czopów.
- W pozie modelu J1→J2 ma kąt −0,038°, J2→J3 +0,015°. Zero ustala kalibracja.

**Nie da się ustalić z siatek:** łożyska, silniki, profile, wałki to części kupne odtworzone z gabarytów (ich rzeczywiste wymiary: brak). Nie mierzyłem: limitów J1/J2/J3, punktów krańcówek, opory Z, tabel kolizji – wartości biorę z YAML.

### Wysokości (nad z = 0; nad blatem +20)

| Płaszczyzna | Z=−104 | Z=0 | Z=+162 |
|---|---|---|---|
| TCP chwytaka / nakładki od–do | −11,65 / −9,55…16,25 | 92,35 / 94,45…120,25 | 254,35 / 256,45…282,25 |
| kołnierz narzędzia | 103,35 | 207,35 | 369,35 |
| człon 2: dół / góra | 105,85 / 139,85 | 209,85 / 243,85 | 371,85 / 405,85 |
| człon 1: dół (kołnierz J1) / góra | 152,85 / 186,85 | 256,85 / 290,85 | 418,85 / 452,85 |
| pod przekładnią J1 (Komponent14) | 99,05 | 203,05 | 365,05 |
| silnik J2 (najwyższy na ramieniu) | 221,0 | 325,0 | 487,0 |

„Kołnierz J1” = dolna płaszczyzna `AX2_BTM` (256,85). To moja definicja; YAML jej nie podaje. Stałe: silnik Z do 546,3, łuk przewodów J1 353 (YAML).

## 3. DH

Wszystkie osie równoległe (+Z), α = 0. `h = 207,35 + Z`, `d_t = 0` (kołnierz) albo `−115` (chwytak).

| i | standardowa: θ, d, a, α | zmodyfikowana (Craig): α(i−1), a(i−1), d, θ |
|---|---|---|
| 1 (Z) | 0, h, 0, 0 | 0, 0, h, 0 |
| 2 (J1) | J1, 0, L1, 0 | 0, 0, 0, J1 |
| 3 (J2) | J2, 0, L2, 0 | 0, L1, 0, J2 |
| 4 (J3) | J3, d_t, 0, 0 | 0, L2, d_t, J3 |

```
T_std(θ,d,a,0) = [[cθ,−sθ,0,a·cθ],[sθ,cθ,0,a·sθ],[0,0,1,d],[0,0,0,1]]
T_mod(0,a,d,θ) = [[cθ,−sθ,0,a   ],[sθ,cθ,0,0   ],[0,0,1,d],[0,0,0,1]]

T_B_TCP = [[c123,−s123,0,x],[s123,c123,0,y],[0,0,1,z],[0,0,0,1]]
x = L1·c1 + L2·c12        y = L1·s1 + L2·s12        z = 207,35 + Z + d_t
phi = J1 + J2 + J3        (c12 = cos(J1+J2), c123 = cos phi)
```
Obie tabele sprawdzone numerycznie na wszystkich 32 wektorach (identyczne macierze).

## 4. IK

```
r² = x² + y²                     warunek: |L1−L2| ≤ r ≤ L1+L2 = 279,93 (tolerancja 0,001)
c2 = (r² − L1² − L2²)/(2·L1·L2)  przyciąć do [−1, 1]
J2 = +acos(c2) (E1)  albo  −acos(c2) (E0)
J1 = atan2(y, x) − atan2(L2·sin J2, L1 + L2·cos J2)      zawinąć do (−180°, 180°]
J3 = wrap180(phi_zadane − J1 − J2)                       kompensacja orientacji
Z  = z_S − 227,35 − d_t
```
Firmware nie zawija J1 po odejmowaniu; dla |J1| > 180° wynik i tak odpada na limicie.

Kolejność sprawdzeń (jak `validate_point`): strefa kolumny `(x+148)² + y² < 109²` → zasięg → limity J1 [−105,5; 107], J2 [−114; 117] → tabela kolizji (gdy sign J1 = sign J2, `|J2| > limit(|J1|) + 0,02`) → z chwytakiem i Z < −88: zakaz x ≤ 84 i |y| ≤ 178. Do tego J3 [−180; 180] i skręt przewodu od położenia startowego ≤ 180° (przy ±180 kompensacja przeskoczy o 360°: taki ruch trzeba planować).

Tabele limitu J2 (liniowo między wierszami, poniżej 50° zwykły limit), YAML `kolizje[1]` i `narzedzie`; **nie weryfikowałem ich ponownie**:

| \|J1\| | 50 | 55 | 60 | 65 | 70 | 75 | 80 | 85 | 90 | 95 | 100 | 105 | 110 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bez chwytaka | 120 | 116 | 113 | 110 | 107 | 104 | 101 | 97 | 93 | 86 | 80 | 74 | 67 |
| z chwytakiem | 116 | 112 | 109 | 106 | 103 | 101 | 99 | 97 | 89 | 82 | 76 | 70 | 64 |

## 5. Jakobian i osobliwości

`[ẋ ẏ ż φ̇]ᵀ = J · [J1̇ J2̇ J3̇ Ż]ᵀ`, kąty w rad:
```
J = [[−L1·s1 − L2·s12, −L2·s12, 0, 0],
     [ L1·c1 + L2·c12,  L2·c12, 0, 0],
     [ 0, 0, 0, 1],
     [ 1, 1, 1, 0]]
det(J_xy) = L1·L2·sin J2 ;  |det J| pełnej macierzy = L1·L2·|sin J2|
J1̇ = ( c12·ẋ + s12·ẏ) / (L1·s2)
J2̇ = −((L1·c1 + L2·c12)·ẋ + (L1·s1 + L2·s12)·ẏ) / (L1·L2·s2)
J3̇ = φ̇ − J1̇ − J2̇
```
Osobliwości: J2 = 0 (pełny wyprost, **w środku zakresu** – przez nią przechodzi zmiana E0↔E1; ruch promieniowy przy brzegu wymaga dużych prędkości stawów). J2 = ±180° leży poza limitami. Przy interpolacji liniowej nie zmieniać E i ograniczać prędkość przy |sin J2| małym. Jakobian sprawdzony różnicami skończonymi w 2 punktach.

## 6. Obszar roboczy

![Obszar roboczy](img/rys_obszar.svg)

Siatka 0,5 mm, obie konfiguracje, limity + tabele + strefa kolumny; bez sprawdzania toru.

| Przypadek | Pole | r min…max | x |
|---|---|---|---|
| bez chwytaka | 1291 cm² | 146,3 … 279,93 | −180,5 … 279,5 |
| z chwytakiem, Z ≥ −88 | 1270 cm² | 146,3 … 279,93 | −180 … 279,5 |
| z chwytakiem, Z < −88 | 1092 cm² | 146,3 … 279,93 | −173,5 … 279,5 |

r_min wynika z limitu J2: 146,26 mm przy J2 = +117°, 152,46 mm przy −114°. Zakres pionowy 266 mm. Strefę kolumny firmware sprawdza tylko w `MOVE` (celu), nie w `JOG`. Ruch osiowy może być odrzucony mimo dozwolonego celu (firmware sprawdza prostokąt kątów start–cel).

## 7. Rozdzielczość i prędkości

200 kroków × 16 mikrokroków; wartości z `config.h`, nie sprawdzone na silnikach (moment, gubienie kroków: brak danych).

| Oś | Kroki na jedn. | Krok | v max | a | silnik obr/min | TCP na krok przy r_max |
|---|---|---|---|---|---|---|
| J1 (20:1) | 177,7778 /° | 0,005625° | 22,5 °/s | 11,25 °/s² | 75 | 0,0275 mm |
| J2 (3,75:1) | 33,3333 /° | 0,03° | 32 °/s | 16 °/s² | 20 | 0,073 mm |
| J3 (3,75:1) | 33,3333 /° | 0,03° | 36 °/s | 18 °/s² | 22,5 | 0 (tylko orientacja) |
| Z (T8x8) | 400 /mm | 0,0025 mm | 7,5 mm/s | 3,75 mm/s² | 56 | – |

Błąd kąta 0,1° daje na TCP przy pełnym wyproście: J1 0,49 mm, J2 0,24 mm. Maksymalna teoretyczna prędkość TCP w płaszczyźnie: **188 mm/s** (J1 i J2 razem, J2 ≈ 0); sam J1: 110 mm/s. Rozdzielczość nie jest dokładnością: luzy przekładni, pasków i śruby nieznane.

## 8. Masy (URDF)

Szacunek: PrusaSlicer (5 ścianek 30%) dla części z `masy.json`, reszta objętość × gęstość; **założenia**: NEMA17 280 g, 6808 33 g, łożysko oporowe 150 g, SCS8+LM8 55 g, PETG przy 60% wypełnienia. Środki mas i tensory: YAML, sekcja `masy`. Układy członów jak w `cad/v3/README.md` (z od z=0 modelu; w poziomie: rama/wózek/człon1 na J1, człon2 na J2, j3 i chwytak na J3).

| Człon | Masa kg | Środek masy [m] | URDF przed P14 |
|---|---|---|---|
| rama | 3,244 | −0,128; −0,001; 0,236 | 3,0 |
| wózek | 1,497 | −0,086; 0,000; 0,231 | 0,8 |
| człon1 | 0,895 | 0,076; 0,000; 0,275 | 0,5 |
| człon2 | 0,634 | 0,071; 0,000; 0,244 | 0,35 |
| j3 | 0,031 | 0; 0; 0,225 | 0,15 (tool_link) |
| chwytak | 0,074 (YAML 0,10) | 0; 0,002; 0,159 | – |

Na osi Z wisi ok. 3,13 kg (YAML P8: ok. 3,5). Pominięte: paski, prowadnik łańcuchowy, część śrub, ładunek.

## 9. Wektory testowe i porównanie z repo

`wektory_testowe.json`: L1 = 139,93, L2 = 140,0. `status_*`: `OK`, `OUT_OF_REACH`, `JOINT_LIMIT`, `EXCLUSION_ZONE`. FK o numerach z kolizją są celowe (pole `kolizja_…`).
Przepuszczone przez kopię repo: `webapp/backend/kinematics_mm.py` i `sim/kinematics.py`: FK max różnica **6·10⁻⁵ mm**, IK **4,6·10⁻⁵°** (zaokrąglenie wektorów do 4 miejsc), statusy: 0 niezgodności. Te same wektory sprawdza CI (`tests/firmware/test_dokumentacja.py`, Python). IK w firmware C++ jest nimi testowana od wersji 2.6 (0,01°).

## 10. Do zrobienia w software (znalezione przy okazji)

1. (P12, **zrobione w firmware 2.6**: `MOVE … P`, tryb w panelu) Brak kompensacji orientacji: `MOVE` i interpolacja liniowa (`_run_linear` wysyła `tool` tylko w ostatnim odcinku) obracają narzędzie razem z J1+J2.
2. (P13, **stałe dodane**, kierunki nadal niesprawdzone) Kierunek: jest tylko `J2_DIR_INVERTED`. Dla J1 (cykloida odwraca obrót), Z i TOOL brak stałej; sprawdzić `JOGR` przed pierwszym `HOME`.
3. (P14, **zrobione**: `sim/make_urdf.py`) `sim/scara.urdf`: wysokości są umowne (TCP przy Z=0 wychodzi 0,103 m, model: kołnierz 0,207, palce 0,092); przegub J1 leży 0,173 m od początku `world`/kolumny (0,025 + 0,148); masy jak w tabeli §8.
4. Firmware `Z` to współrzędna osi, nie wysokość TCP – przeliczać wg §1.
5. `ramie.promien_obudowy_przekladni_J1_mm = 80` nie odpowiada obrysowi 164 × 68 mm; w YAML oznaczone jako błędne, kod tego pola nie używa.

## 11. Kalibracja na zbudowanym robocie

Kolejność: kierunki → luzy → kroki Z → zero J2 → L1/L2 → zero J1 → pion. Do każdego punktu dojeżdżać z tej samej strony. Na TCP igła lub pisak w osi J3; papier na sztywnej płycie. Dokładności to oczekiwania (założenie), nie wynik prób.

| Co | Jak | Narzędzie / dokładność | Pole YAML |
|---|---|---|---|
| Kierunki | `JOGR J1 5`, `J2 5`, `TOOL 5` → CCW z góry; `Z 5` → w górę | oko | – (stałe w `config.h`) |
| Luz | czujnik przy TCP, dojazd z obu stron po kolei na każdej osi; kąt = luz/ramię | czujnik zegarowy 0,01 mm | brak pola – dodać `kalibracja.luz` |
| Kroki/mm Z | ruch 150 mm (np. −50 → 100); `nowe = 400·zadane/zmierzone` | suwmiarka / liniał; ±0,1 mm na 150 | `naped.Z.kroki_na_mm` |
| Zero J2 (lewa/prawa ręka) | niżej | liniał stalowy 0,3 mm → ok. 0,1° | `krancowki.J2.kontakt_deg_konwencja_modelu` |
| L2 | J1 stałe; punkty przy J2 = −90 i +90; `L2 = cięciwa/2` (nie zależy od zera J2) | liniał ±0,5 → L2 ±0,25 mm | `ramie.L2_mm` |
| L1 | J2 = 0; punkty przy J1 = −45 i +45; `r0 = cięciwa/√2`; `L1 = r0 − L2` | liniał ±0,5 → L1 ±0,4 mm | `ramie.L1_mm` |
| Przełożenia J2/J3 | zadać 90°, zmierzyć kąt między kreskami | kątomierz cyfrowy ±0,2° | `naped.J2/J3.przelozenie` |
| Zero J1 | J1 = J2 = 0; odległość TCP od linii bocznej ściany profili (y = ±92,5, przedłużona liniałem) ma być 92,5; `Δ = atan(Δy/279,9)` | liniał długi; 0,5 mm → 0,1° | `krancowki.J1.kontakt_deg` |
| Zero Z | zmierzyć wysokość kołnierza nad blatem po `HOME`; oczekiwane 227,35 + Z | suwmiarka/wysokościomierz ±0,2 | `krancowki.Z.kontakt_mm` |
| Prostopadłość Z | kątownik przy TCP, przejazd 150 mm w X i Y | czujnik 0,01 | brak pola |
| Poziom ramienia | wysokość TCP nad blatem w 5–6 punktach obszaru | czujnik/wysokościomierz | brak pola |

**Zero J2:** wybrać punkt r ≈ 198 mm (J2 = ±90). Ustawić `J1 = a − 45, J2 = +90`, zaznaczyć A; potem `J1 = a + 45, J2 = −90`, zaznaczyć B. Przy zerowym błędzie A = B. Przy błędzie δ (prawdziwe J2 = zadane + δ) promienie się różnią:
`δ [rad] = (r_B − r_A) · r / (2·L1·L2·sin 90°)`, czyli ok. **0,29° na 1 mm** rozstawu kropek. r_A, r_B mierzyć od śladu osi J1 (A dalej od osi ⇒ δ < 0).
Poprawki (błąd: prawdziwy = zadany + δ): `kontakt_deg_konwencja_modelu = 115 − δ2`; `J1.kontakt_deg = −106,5 + Δ1`. Po zmianie: YAML → `config.h` → testy. Powtórzyć pomiar.
