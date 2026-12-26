# SCARA — okablowanie

Dla firmware **SCARA-FW 2.6** (`src/main/config.h`), modelu `SCARA_FRAME_V3` v25 i chwytaka v3. Stan: 2026-12-26.
Robot w tej wersji nie jest zbudowany: nic poniżej nie zostało sprawdzone na sprzęcie.

Sprzęt: Arduino Mega 2560, 4× TB6600, 4× NEMA17, serwo MG90S, 3× krańcówka-mikrostyk (typ Ender 3), zasilacz 24 V 8,3 A.

| Rysunek | Plik |
| --- | --- |
| Schemat blokowy | [`img/schemat.svg`](img/schemat.svg) |
| 1: zasilanie 230 V / 24 V | [`img/schemat_1.svg`](img/schemat_1.svg) |
| 2: sterowanie i silniki | [`img/schemat_2.svg`](img/schemat_2.svg) |
| 3: krańcówki, serwo, masy | [`img/schemat_3.svg`](img/schemat_3.svg) |
| Wiązki na robocie | [`img/rozmieszczenie.svg`](img/rozmieszczenie.svg) |
| Wszystkie schematy (A3) | [`img/schemat.pdf`](img/schemat.pdf) |
| Lista przewodów | [`lista_przewodow.csv`](lista_przewodow.csv) |

![Schemat blokowy](img/schemat.svg)

To jest aktualna mapa pinów. Starsze szkice (PR #1, gałęzie `scara-robot-v1` i `scara-project-scaffold-7917`) miały inne piny (D2–D10, krańcówki D18/D19 albo D22/D23) — nie wracać do nich.

## 1. Zasilanie

![Zasilanie](img/schemat_1.svg)

| Obwód | Źródło | Zasila |
| --- | --- | --- |
| Silniki | PS1 24 V / 8,3 A → F1 → K1 → F2–F5 | VCC/GND każdego TB6600 |
| Logika | 9 V (barrel jack) | Arduino Mega |
| Serwo | UBEC 5 V ≥ 2 A z 24 V (za F1, przed K1) | MG90S |

- **E-STOP** (grzybek NC) i **START** przełączają tylko cewkę przekaźnika K1 (24 V DC, styk NO ≥ 20 A DC). Styki grzybków mają małą obciążalność DC (przykład: [Omron A22E, DC-13 1 A przy 30 V](https://www.ia.omron.com/products/family/1111/specification.html), 2026-12-26). Po zwolnieniu grzybka napięcie nie wraca samo.
- **D2 (1N4007)** w przewodzie podtrzymania (anoda od zacisku 87, katoda do węzła W08): bez niej START przez W09 zasilałby listwę (kondensatory TB6600 i silniki) przez styk przycisku i przewód 0,5 mm², zanim K1 się zamknie. Alternatywa: przekaźnik dwustykowy z osobnym stykiem podtrzymania. Spadek ok. 0,7–1 V dotyczy tylko podtrzymania (cewka dostaje ok. 23 V); załączenie idzie przez START bez diody, a napięcie podtrzymania przekaźnika jest dużo niższe od znamionowego — potwierdzić w karcie wybranego K1.
- Wariant minimalny: sam wyłącznik 24 V w zasięgu ręki. Musi mieć obciążalność DC ≥ 10 A.
- UBEC jest przed K1, żeby po E-STOP chwytak nie puścił detalu. UBEC musi przyjmować ≥ 30 V (moduły „do 6S” mają za mały zapas).
- **Masy.** Wejścia TB6600 są optoizolowane, więc dla samych sterowników 0 V z 24 V nie musi być łączone z GND Arduino. UBEC zasilany z 24 V zwykle nie izoluje, więc masy łączą się przez niego. Robimy to w jednym miejscu (W84). Jeśli izolacja ma zostać: serwo z osobnego zasilacza 5 V, bez F6/W14–W16.
- Serwa nie zasilać z pinu 5 V Arduino.

## 2. Sterowniki TB6600 → Arduino Mega

![Sterowanie i silniki](img/schemat_2.svg)

Wspólna katoda: `PUL−`, `DIR−`, `ENA−` każdego sterownika do GND Arduino (listwa XG), wejścia `+` do pinów:

| Sterownik (oś) | PUL+ | DIR+ | ENA+ | PUL−/DIR−/ENA− |
| --- | ---: | ---: | ---: | --- |
| Z (śruba) | 22 | 23 | 24 | GND Arduino |
| J1 (bark, 20:1) | 26 | 27 | 28 | GND Arduino |
| J2 (łokieć, pasek 60/16) | 30 | 31 | 32 | GND Arduino |
| TOOL (J3, pasek 60/16) | 34 | 35 | 36 | GND Arduino |

| Zacisk TB6600 | Podłączenie |
| --- | --- |
| VCC | +24 V za bezpiecznikiem F2–F5 |
| GND | 0 V (XM) |
| A+, A− | pierwsza cewka |
| B+, B− | druga cewka |

Pary cewek: multimetr (para ma kilka Ω) albo zwarcie dwóch przewodów — jeśli wał kręci się wyraźnie ciężej, to para. Zamiana A+ z A− odwraca kierunek (alternatywa: `<OŚ>_DIR_INVERTED`).

### ENA: reset, start, odłączenie

ENA aktywne (prąd przez transoptor) = silnik luźny ([instrukcja TB6600 V1.2](https://cdn.hackaday.io/files/1682217197167264/TB6600%20User%20Guide%20V1.2.pdf), 2026-12-26). Przy wspólnej katodzie: **pin LOW lub wysoka impedancja = załączony, HIGH = odłączony**.

| Stan | ENA | Oś Z (przy obecnym 24 V) |
| --- | --- | --- |
| Reset / bootloader (piny w wysokiej impedancji) | transoptor zgaszony | trzyma |
| `setup()`: od `axis.begin()` do `enableAll()` | HIGH | luźna przez ułamek ms–ms (ocena z kodu, niezmierzone) |
| Arduino bez zasilania, 24 V włączone | zgaszony | trzyma |
| `ESTOP`, `LIMIT_HIT` | Z zostaje LOW | trzyma; J1, J2, J3 luźne |
| `DISABLE` | HIGH | **opada** |
| E-STOP sprzętowy / brak 230 V | bez znaczenia | **opada** |

Zachowanie konkretnego egzemplarza sprawdzić bez obciążenia (tabelki i elektronika „TB6600” różnią się między wersjami).

### Opadanie osi Z i hamulec (opcja)

T8x8 nie jest samohamowna (YAML, P8), na osi wisi ok. 3,5 kg (YAML, szacunek). Po odcięciu 24 V wózek może zjechać do dolnego oporu. Przed próbą E-STOP podeprzeć ramię.

- Moment cofający: najwyżej m·g·skok/2π = 3,5·9,81·0,008/6,28 ≈ **0,044 Nm** (obliczenie, bez tarcia).
- Silnik NEMA17 z hamulcem sprężynowym 24 V (zwalniany napięciem), np. [StepperOnline 0,25 Nm / 5 W](https://www.omc-stepperonline.com/nema-17-stepper-059nm84ozin-w-brake-friction-torque-025nm354ozin-17hs19-2004d-b025.html) (2026-12-26). Prąd ok. 0,21 A.
- Cewka na listwie za K1 (W91, W92), równolegle dioda z TVS (sama dioda opóźnia zadziałanie).
- Ograniczenie: przy `DISABLE` hamulec zostaje zwolniony. Sterowanie nim z Arduino wymaga nowego pinu i zmiany firmware.
- Hamulec wydłuża silnik ponad słupek; miejsca, masy i mocowania **nie sprawdzono w modelu**.

## 3. Przełączniki DIP (cztery sztuki tak samo, przy wyłączonym 24 V)

**Kieruj się nadrukiem na obudowie**, tabelki różnią się między wersjami.

| Ustawienie | W [instrukcji V1.2](https://cdn.hackaday.io/files/1682217197167264/TB6600%20User%20Guide%20V1.2.pdf) |
| --- | --- |
| 3200 imp/obr (1/16) | S1 OFF, S2 OFF, S3 ON |
| prąd „1,5 A” | S4 ON, S5 ON, S6 OFF |

Uwaga na opis prądu: pozycja „1,5 A” ma w [tabelkach sprzedawców szczyt 1,7 A](https://thingbits.in/products/tb6600-stepper-motor-driver-controller?taxon_id=1) (2026-12-26). To nie jest przelicznik √2, więc „1,5” nie należy traktować jako pewnej wartości RMS (1,7 A szczytu sinusoidy to 1,2 A RMS). Prądu silników nie ma w YAML: odczytać z tabliczki i nie przekraczać. Firmware zakłada 3200 kroków/obrót.

## 4. Przewody w robocie

![Rozmieszczenie](img/rozmieszczenie.svg)

W modelu jest **25 żył o średnicy zewnętrznej 1,1 mm** (silniki 4×4, serwo 3, krańcówki 3×2), kolor na urządzenie: Z fioletowy, J1 czerwony, J2 pomarańczowy, J3 żółty, serwo niebieski, krańcówki Z/J1/J2 zielony/jasnozielony/turkusowy. Żyły w wiązce mają ten sam kolor — oznaczyć końce koszulkami (A+, A−, B+, B−).

### Dlaczego nie 0,5 mm²

0,5 mm² nie mieści się w 1,1 mm OD i nie pasuje do tras modelu. W silikonie już 0,25 mm² ma [1,9 mm OD](https://www.buerklin.com/en/p/helukabel/insulated-stranded-wires/23206/93F2633/?view=GRID) (Helukabel SiF).

| Przewód | OD | Uwagi |
| --- | --- | --- |
| AWG24, PTFE, 19×0,127 | [1,13 mm](https://www.buerklin.com/en/p/habia-cable/insulated-hook-up-wires/412222419/91F6507) (Habia E 2419); [1,02 mm](https://www.buerklin.com/en/p/kabeltronik/insulated-stranded-wires/571912401/92F308) (Kabeltronik Li5Y) | zgodny z modelem |
| AWG24, ETFE, 19×0,12 | [1,15 mm](https://ie.rs-online.com/web/p/hook-up-wire/8850884) (RS PRO) | zgodny z modelem, +0,05 mm |
| AWG26, silikon, cienkie druciki | [ok. 1,5 mm](https://www.adafruit.com/products/1881) | giętszy, nie pasuje do modelu |
| AWG24, silikon | [ok. 1,6 mm](https://www.newegg.com/p/0PY-012A-00144) | jw. |

(linki z 2026-12-26)

Elektrycznie, na żyłę, przy 1,7 A szczytu (opory: [tabela AWG](https://www.powerstream.com/Wire_Size.htm); 0,5 mm²: 0,036 Ω/m):

| | AWG26 | AWG24 | 0,5 mm² |
| --- | ---: | ---: | ---: |
| opór [mΩ/m] | 134 | 84 | 36 |
| spadek na fazie, J3 (2 × 2,05 m) | 0,93 V | 0,59 V | 0,25 V |
| straty w przewodach silnika J3 | 1,6 W | 1,0 W | 0,4 W |
| ciepło na metr, 1 silnik | 0,77 W | 0,49 W | 0,21 W |
| dopuszczalny prąd (okablowanie wewnętrzne, orientacyjnie) | 2,2 A | 3,5 A | ok. 11 A (AWG20) |

- **Spadek napięcia** jest pomijalny przy 24 V: sterownik czopujący reguluje prąd.
- **Nagrzewanie w wiązce:** peszel J1 (J2 + J3 + serwo w zatrzymaniu) ok. 1,1 W/m przy AWG24; dla wiązki ~5 mm i h = 8 W/m²K to przyrost ok. 9 K w wolnym powietrzu, w peszlu założyć do 20 K (oszacowanie). To mało w porównaniu z tym, co znoszą PETG i izolacja.
- **Geometria** (najmniejsze koło dla równych kółek): 7 żył w rurce J2 (6,5 mm) potrzebuje 3·d, 13 żył w peszlu (9,9 mm) ok. 4,24·d. Dla d = 1,1: 3,3 i 4,7 mm; dla 1,6: 4,8 i 6,8 mm. Grubsze żyły teoretycznie przejdą, ale trasy modelu mają luzy od ok. 0,1 mm i trzeba by je sprawdzić od nowa.
- **Zginanie:** trasy mają miejscami promień 4,4–5 mm (ok. 4×OD). Wg raportu dotyczy to przejść na wózku, w peszlu, w członach i przy J3; prowadnik ma R ≈ 17 mm. PTFE jest sztywniejszy od silikonu, a jego trwałości przy skręcaniu ±107° (J1), ±117° (J2), ±180° (J3) **nie sprawdzono**.

**Wybór:** wszystkie 25 żył **AWG24 (19×0,127), PTFE lub ETFE, OD ≤ 1,15 mm**. Przed montażem próba: 500 wolnych cykli z miernikiem ciągłości . Jeśli żyły pękają — silikon AWG26 o wielu cienkich drucikach, po ponownym sprawdzeniu przejść w modelu. Lista przewodów zakłada, że te same żyły AWG24 idą dalej od wylotu w podstawie (XR) do skrzynki. Jeśli odcinek XR–skrzynka ma być osobnym kablem, można tam dać 0,5 mm².

Ilości do cięcia (model + 100 mm na końce + 500 mm do skrzynki; dwie ostatnie wartości to **założenia**):

| Kolor | Żyły × długość | Razem |
| --- | --- | ---: |
| fioletowy / czerwony | 4 × 1,40 m każdy | 5,6 m każdy |
| pomarańczowy | 4 × 1,70 m | 6,8 m |
| żółty | 4 × 2,05 m | 8,2 m |
| niebieski | 3 × 2,25 m | 6,75 m |
| zielony / jasnozielony / turkusowy | 2 × 0,90 / 1,45 / 1,75 m | 1,8 / 2,9 / 3,5 m |

Długości w modelu policzono z objętości siatek żył i skontrolowano ze skryptem tras (różnica do ok. 5%, dla krańcówki Z ok. 11%).

Montaż: przewlec przed zaciśnięciem wtyków (XH/Dupont nie przejdą przez rurkę J2; ogniwa prowadnika są zamknięte). Nie ściskać żył w peszlu, rurce J2 i osi J3.

## 5. Krańcówki

![Krańcówki, serwo, masy](img/schemat_3.svg)

| Oś | Pin | Styk |
| --- | ---: | --- |
| J1 | 2 | NC → pin, C → GND |
| J2 | 3 | NC → pin, C → GND |
| Z | 18 | NC → pin, C → GND |

Mikrostyk Ender 3 ma dwa przewody; VCC nie jest potrzebne. **Nigdy nie podłączać 5 V do mikrostyku.**

**Stan obecny:** `LIMIT_ACTIVE_STATE LOW` (pod czujnik optyczny albo styk NO). Ze stykiem NC wciśnięta krańcówka daje HIGH, czyli firmware by jej nie rozumiał. **Zalecenie: NC + `HIGH`** — przerwany przewód czyta się jak wciśnięta krańcówka, a w czasie jazdy linia jest zwarta do GND (mało podatna na zakłócenia). Skutek: niepodłączony pin jest „wciśnięty”, więc bez krańcówek trzeba zewrzeć piny 2, 3, 18 do GND.

### Pomiar (przed pierwszym uruchomieniem)

1. Wszystko bez zasilania, wtyk odłączony od Arduino. Miernik w trybie ciągłości na dwóch przewodach przy wtyku.
2. Puszczony przycisk piszczy, wciśnięty nie → **NC** → `LIMIT_ACTIVE_STATE HIGH`.
3. Puszczony cisza, wciśnięty piszczy → **NO** → przełożyć na NC, jeśli płytka to umożliwia; inaczej zostawić `LOW`.
4. Poruszać przewodem i prowadnikiem: sygnał nie może przerywać.

### Czy wystarczy zmienić jedną stałą

- **Logika firmware: tak.** `limitPressed()` i tryb przerwania (`RISING`/`FALLING`) wynikają ze stałej; homing i filtr `LIMIT_CONFIRM_MS` używają `limitPressed()`.
- **Testy: nie.** `tests/firmware/host_main.cpp` ma na sztywno „wciśnięta = LOW” (linie z `digitalRead` i wykrywaniem zbocza). Próba na kopii repo: sama stała → 74 testy nie przechodzą z 113; stała + atrapa → 113 przechodzi.
- **Symulator panelu** (`webapp/`) nie modeluje poziomów pinów — bez zmian.
- **Luka:** przerwanie reaguje tylko na zbocze. Przewód przerwany w czasie jazdy zatrzyma robota; przerwany wcześniej nie zostanie zgłoszony aż do `HOME` tej osi, które skończy się `HOMING_FAIL` po odjeździe do 18° (J1), 24° (J2) lub 8 mm (Z) w stronę przeciwną do krańcówki. Potrzebne sprawdzenie poziomu przed ruchem i przed `HOME`.
- **Homing nie filtruje impulsów.** Przy NO linia w czasie najazdu „wisi” na wewnętrznym pull-upie i impuls od silników może ustawić fałszywe zero.

### Zakłócenia

Krańcówki biegną razem z przewodami silników (podstawa, słupek, prowadnik, wózek, peszel). Środki: skręcona para sygnał + GND; skręcone pary cewek (A+/A−, B+/B−), o ile mieszczą się w trasie; osobny GND na każdą krańcówkę; NC. Jeśli mimo to pojawia się `LIMIT_HIT` bez dotknięcia: filtr przy Arduino (pull-up 4,7 kΩ do 5 V, 1 kΩ szeregowo, 100 nF do GND, stała czasowa ok. 0,6 ms < 5 ms; schemat na arkuszu 3).

## 6. Chwytak — serwo MG90S

| Przewód MG90S | Podłączenie |
| --- | --- |
| Pomarańczowy (sygnał) | pin **44** przez 330 Ω |
| Czerwony (+) | +5 V z UBEC |
| Brązowy (GND) | GND UBEC **oraz** GND Arduino |

- Prąd w zablokowaniu: [700 mA](https://cdn.shopify.com/s/files/1/1509/1638/files/MG90S_Micro_Servo_Datenblatt_AZ-Delivery_Vertriebs_GmbH.pdf) do [750–860 mA](https://www.tinytronics.nl/product_files/000263_Data_Sheet_of_MG90S_Analog_Servo_Motor.pdf) (2026-12-26). UBEC ≥ 2 A, kondensator 1000 µF przy wyjściu.
- Spadek na 2 × 2,25 m AWG24 przy 0,86 A: ok. 0,33 V (serwo dostaje ok. 4,7 V przy 5,0 V na UBEC; zakres 4,8–6 V). Ustawić UBEC na ok. 5,3 V, jeśli ma regulację.
- Kąt i kierunek: `JAW_SERVO_CLOSED_DEG`, `JAW_SERVO_DIR`; ustawić na `JAW 0` i `JAW 40` przed założeniem zębatki. Po każdym resecie Arduino szczęki otwierają się na 40 mm (`setup()`).
- **Timery:** biblioteka Servo na Mega bierze jako pierwszy [Timer5](https://raw.githubusercontent.com/arduino-libraries/Servo/master/src/avr/ServoTimers.h), a Timer1 dopiero powyżej 12 serw. `motion.h` używa Timer1, kanał B — przy jednym serwie konfliktu nie ma. `analogWrite` na 44–46 przestaje działać.

## 7. Bilans mocy i zabezpieczenia

| Odbiornik (z 24 V) | Typowo | Górne ograniczenie |
| --- | ---: | ---: |
| 4 × TB6600 + silnik | ok. 2,2 A (4 × 13 W; założenie R fazy 2,3 Ω, straty sterownika 3 W) | 6,8 A (4 × 1,7 A) |
| UBEC (serwo) | 0,06 A | 0,21 A |
| Cewka K1 | 0,1 A (założenie) | 0,1 A |
| Hamulec (opcja) | 0,21 A | 0,21 A |
| **Razem** | **ok. 2,6 A** | **ok. 7,3 A** z 8,3 A |

5 V logiki: Mega ok. 70 mA (założenie) + wejścia TB6600 po 8–15 mA na pin w stanie HIGH (najwyżej 8 naraz: ok. 120 mA). Przy 9 V na wejściu stabilizator traci ok. 0,8 W.

| Zabezpieczenie | Wartość | Przewód |
| --- | --- | --- |
| Gniazdo 230 V | T3,15 A | 3×1,0 mm² |
| F1 (za zasilaczem) | 7,5 A | 1,0 mm² |
| F2–F5 (każdy TB6600) | 3 A | 0,75 mm² |
| F6 (UBEC) | 2 A | 0,5 mm² |

## 8. Bezpieczeństwo

- **230 V:** zamknięta obudowa, osłonięte zaciski, odciążenie kabla; prace tylko przy wyjętej wtyczce. Przełącznik 115/230 V zasilacza (jeśli jest) na 230 V. Część 230 V niech sprawdzi osoba z uprawnieniami.
- **PE:** zacisk PE zasilacza i rama 2020 (W04, oczko i podkładka ząbkowana). Jeśli profile są anodowane, powłoka może izolować — sprawdzić ciągłość miernikiem. PE nie łączyć celowo z 0 V.
- Nie rozłączać i nie wpinać silnika przy włączonym 24 V.
- E-STOP sprzętowy: **Arduino o nim nie wie** i dalej uważa osie za zbazowane. Po każdym E-STOP: podeprzeć/sprawdzić Z, `HOME` od nowa.
- E-STOP w panelu nie zastępuje sprzętowego (nie działa przy zawieszonym USB, komputerze, Arduino).

## 9. Kolejność uruchomienia i test

1. Miernikiem, bez zasilania: brak zwarcia 24 V–0 V, ciągłość PE–rama, krańcówki (pkt 5). Ustawić `LIMIT_ACTIVE_STATE`.
2. Sprawdzić DIP-y (3200 imp/obr, prąd) **przed** podaniem 24 V.
3. UBEC bez serwa: ustawić i zmierzyć 5 V.
4. USB (bez 24 V): wgrać firmware, w monitorze portu (115200) `PING` → `OK PONG`.
5. Puścić E-STOP, nacisnąć START, komenda `ENABLE` — silniki „sztywnieją”.
6. Ustawić ramię ręcznie na wprost (|J1| ≤ 45°, J2 ok. 0). **Nie wysyłać jeszcze `HOME`.** `SPEED 10`, potem `JOGR J1 5` i `JOGR J2 5`: obie osie o 5° PRZECIWNIE do ruchu wskazówek zegara (z góry); `JOGR TOOL 5` tak samo; `JOGR Z 5` podnosi wózek o 5 mm. Zły kierunek: stała tej osi (`J1_DIR_INVERTED`, `J2_DIR_INVERTED`, `Z_DIR_INVERTED`, `TOOL_DIR_INVERTED`) na 1 w `config.h` i ponowne wgranie. Zamiast tego można zamienić A+ z A− przy wyłączonym 24 V, ale nie jedno i drugie naraz.
7. Wcisnąć ręcznie każdą krańcówkę (`ERR LIMIT_HIT` z nazwą osi), `ENABLE`, dopiero potem `HOME`, z ręką na E-STOP.
8. `JAW 0`, `JAW 20`, `JAW 40`.
9. Dalej z panelu `webapp/`, najpierw 10–20% prędkości.

Z chwytakiem: `GRIPPER_MOUNTED 1` przed pierwszym ruchem.

## Checklist

- [ ] GND Arduino ↔ PUL−/DIR−/ENA− wszystkich TB6600.
- [ ] GND Arduino ↔ OUT− UBEC (jedno połączenie, W84).
- [ ] PE ↔ zasilacz ↔ rama.
- [ ] DIP ×4: 3200 imp/obr, prąd ≤ znamionowego silnika.
- [ ] `LIMIT_ACTIVE_STATE` zgodne z pomiarem krańcówek.
- [ ] E-STOP w zasięgu ręki, sprawdzony przy podpartym ramieniu.
- [ ] 500 cykli próbnych przewodów z miernikiem ciągłości.
- [ ] Pierwsze ruchy: mała prędkość, ręka na E-STOP.

## Materiały elektryczne

Pełna lista części robota, razem z mechaniką: [`BOM.md`](BOM.md).

| Oznaczenie | Element | Parametry | Ilość |
| --- | --- | --- | --- |
| X1 | gniazdo IEC C14 z wyłącznikiem i oprawką bezpiecznika | 230 V, 10 A | 1 |
| F0 | bezpiecznik do X1 | T3,15 A 250 V | 1 |
| kabel 230 V | kabel sieciowy z wtyczką | IEC C13, 3×1,0 mm² | 1 |
| PS1 | zasilacz impulsowy | 24 V 8,3 A (200 W), zacisk PE | 1 |
| F1 | bezpiecznik z oprawką | 7,5 A, ≥ 32 V DC | 1 |
| F2–F5 | bezpiecznik z oprawką | 3 A, ≥ 32 V DC | 4 |
| F6 | bezpiecznik z oprawką | 2 A, ≥ 32 V DC | 1 |
| K1 | przekaźnik z podstawką | cewka 24 V DC, styk NO ≥ 20 A DC | 1 |
| D2 | dioda prostownicza | 1N4007 (1 A, 1000 V) | 1 |
| D3 | dioda gaszeniowa cewki K1 | 1N4007 | 1 |
| S1 | wyłącznik awaryjny grzybkowy, ryglowany | styk NC, DC-13 ≥ prąd cewki K1 | 1 |
| S2 | przycisk chwilowy START | styk NO | 1 |
| XP/XM | listwa zaciskowa 24 V / 0 V | XP1–XP6, XM1–XM8, ≥ 10 A | 1 |
| XG | listwa mas logiki | zaciski XG0–XG8 | 1 |
| A1 | Arduino Mega 2560 | ATmega2560, 5 V | 1 |
| G2 | zasilacz wtyczkowy | 9 V DC, wtyk 5,5/2,1 mm, plus w środku | 1 |
| W30 | kabel USB | A–B | 1 |
| U1–U4 | sterownik TB6600 | 9–42 V DC, 3200 imp/obr | 4 |
| M1–M4 | silnik krokowy NEMA17 | 200 kroków/obr, 4 żyły | 4 |
| M5 | serwo MG90S | 4,8–6 V | 1 |
| G1 | UBEC / przetwornica obniżająca | wejście ≥ 30 V, wyjście 5 V ≥ 2 A | 1 |
| C1 | kondensator elektrolityczny | 1000 µF / 10 V | 1 |
| R1 | rezystor | 330 Ω 0,25 W | 1 |
| S_Z, S_J1, S_J2 | krańcówka mikrostyk typu Ender 3 | 2 przewody, styk NC | 3 |
| XR-M1…M4 | złącze pośrednie (para wtyk + gniazdo) | 4 piny, ≥ 2 A na pin, AWG24 | 4 pary |
| XR-M5 | złącze pośrednie (para) | 3 piny | 1 para |
| XR-S_Z, S_J1, S_J2 | złącze pośrednie (para) | 2 piny | 3 pary |
| wtyki M1–M4 | wtyk do silnika | 4 żyły, typ i wymiar zmierzyć | 4 |
| wtyki S | wtyk do krańcówki | 2 piny | 3 |
| wtyk M5 | złącze JR do serwa | 3 piny, raster 2,54 | 1 |
| żyły fioletowy | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, fioletowy | 5.60 m |
| żyły czerwony | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, czerwony | 5.60 m |
| żyły pomarańczowy | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, pomarańczowy | 6.80 m |
| żyły żółty | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, żółty | 8.20 m |
| żyły zielony | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, zielony | 1.80 m |
| żyły jasnozielony | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, jasnozielony | 2.90 m |
| żyły turkusowy | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, turkusowy | 3.50 m |
| żyły niebieski | przewód AWG24 19×0,127, PTFE lub ETFE | OD ≤ 1,15 mm, niebieski | 6.75 m |
| W01–W03 | przewód 230 V | 3×1,0 mm² | wg skrzynki |
| W04 | przewód PE żółto-zielony | 1,5 mm² | wg skrzynki |
| W05, W06, W12, W13 | przewód 24 V | 1,0 mm², czerwony i czarny | wg skrzynki |
| W17–W28 | przewód 24 V | 0,75 mm², czerwony i czarny | wg skrzynki |
| W07–W11, W14–W16, W47, W48 | przewód sterujący | 0,5 mm² | wg skrzynki |
| W84 | przewód masy UBEC–XG | 0,75 mm², czarny | wg skrzynki |
| W31–W46 | przewód sygnałowy | 0,25 mm² | wg skrzynki |
| końcówki | tulejki, widełki, konektory 6,3, oczko M5 | 0,25–1,5 mm² | komplet |
| PE rama | śruba M5 + podkładka ząbkowana + nakrętka teowa | M5, profil 2020 | 1 |
| opis | koszulki termokurczliwe i oznaczniki żył | pod OD 1,1 mm | komplet |
| obudowa | skrzynka sterownicza zamykana z dławnicami | mieści PS1, 4× TB6600, A1, K1 | 1 |
| OPCJA Y1 | silnik Z z hamulcem sprężynowym | 24 V, 0,25 Nm, 5 W | 1 |
| OPCJA D1 | dioda + TVS na cewce hamulca | dobrać do cewki | 1 kpl |
| OPCJA W91–W92 | przewód do hamulca | 0,5 mm² | wg trasy |
| OPCJA filtr | rezystory 4,7 kΩ i 1 kΩ, kondensator 100 nF | po jednym na krańcówkę | 3 kpl |

## Do zmierzenia (Maciej)

1. Krańcówki: NC czy NO, które wyprowadzenia (pkt 5).
2. Silniki: model, prąd i opór fazy, pary cewek, typ i wymiar wtyku (wtyki J2 i J3 są też potrzebne do pokryw).
3. TB6600: zdjęcie tabelki DIP; czy przy niepodłączonym ENA silnik trzyma.
4. Trasa od wylotu w podstawie do skrzynki (założono 500 mm) — przed cięciem.
5. Zapas na zarobienie końców (założono 2 × 50 mm).
6. Długość i wtyk przewodu serwa; prąd serwa w chwytaku.
7. UBEC: maksymalne napięcie wejściowe, czy wejście i wyjście mają wspólną masę.
8. Zasilacz: model, czy ma zacisk PE i przełącznik napięcia.
9. Po złożeniu: temperatura sterowników i silników po 30 min.

## Pytania do agenta software

1. Zmiana `LIMIT_ACTIVE_STATE` na `HIGH` razem z atrapą w `tests/firmware/host_main.cpp` i opisem w `docs/STATUS.md` — po pomiarze.
2. Sprawdzanie poziomu krańcówek (nie tylko zbocza) przed `MOVE`/`JOG`/`HOME`, z możliwością odjazdu od wciśniętej.
3. Filtr (kilka odczytów) w `runUntilLimit()`.
4. Sygnał E-STOP do Arduino (styk pomocniczy K1 na wolny pin): unieważnienie homingu. Wymaga wyboru pinu; istniejące piny bez zmian.
5. Jeśli będzie hamulec: czy ma nim sterować firmware (nowy pin, kolejność: załącz sterownik → zwolnij hamulec).

## Zmiany względem poprzedniej wersji dokumentu

- Przewody silników: AWG24 zamiast „min. 0,5 mm²”, bo trasy w modelu mają żyły 1,1 mm.
- Krańcówki: mikrostyki NC zamiast czujników optycznych. Stała `LIMIT_ACTIVE_STATE LOW` do zmiany po pomiarze (P11 w [`pytania_geometria.md`](pytania_geometria.md)).
- Masy: przy UBEC z 24 V bez izolacji 0 V zasilacza łączy się z GND Arduino przez UBEC.
- Doszły: PE, bezpieczniki, przekaźnik K1 z E-STOP i START, kondensator i rezystor serwa.
- Poza modelem: skrzynka, odcinek od podstawy do skrzynki i hamulec Z. Ich wymiary to założenia.
