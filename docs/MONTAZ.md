# MONTAŻ — krok po kroku

Stan projektu: robot w wersji v25 nie był jeszcze składany. Pewność: kolejność i kontrole wynikają z modelu i raportów, niczego nie sprawdzono na częściach; **[?]** oznacza miejsce niepewne lub nieopisane w projekcie. Ilości i źródła śrub: [BOM.md](BOM.md), dział F. Układ: X od kolumny w stronę ramienia, Z w górę, spód słupków z = 0, blat z = −20. Schemat: [WIRING.md](WIRING.md); wymiary: [KINEMATYKA.md](KINEMATYKA.md), [config/geometria_robota.yaml](../config/geometria_robota.yaml).

![Zespoły](img/scara_zespoly.jpg)

## 0. Przed rozpoczęciem
- Części: komplet z BOM; wydruki wg [DRUK.md](DRUK.md). Najpierw ustalić, czy płyty, mocowanie silnika Z i uchwyty krańcówek są już wydrukowane.
- Wtopić wkładki M3 (22 szt.: wózek 8, koło J3 4, chwytak 10), otwory Ø4,0. Kontrola: lico równo, śruba wchodzi prosto.
- Rurkę M10×1 skrócić do 96 mm, sfazować otwór 0,5 mm z obu stron, wygładzić.
- Zmierzyć: łożyska oporowe (model Ø65; numer 00061535 to 45×65×14), otwory nakrętki T8 (11 × 11).
- Typowy błąd: zakup „oporowego 40×65” lub zwykłej nakrętki M10 (skok 1,5) zamiast M10×1.

## 1. Rama
- Części: profile 4×500, 2×300, 6×145, 2×70; ok. 20 łączników **[?]** (typ nie jest w modelu); 4 stopki, 8× M5×10 + nakrętki teowe.
- Kolejność: dół (2×300 + 4×145) → słupki → góra (2×70 + 2×145). Nakrętki teowe dla płyt, stopek i uchwytu prowadnika włożyć przed zamknięciem rowków.
- Stopki: najpierw M5 do profilu, potem M6 do stołu (łeb M6 zasłania klucz do M5).
- Kontrola: dół 300 × 185 mm na zewnątrz; słupki 110 (X) × 185 (Y) mm na zewnątrz; przekątne równe, słupki w pionie.
- Typowy błąd: skręcenie na gotowo przed sprawdzeniem przekątnych; wałki potem się klinują.

## 2. Oś Z
- Części: płyta dolna (4× M5×16), 608, 2 pierścienie Ø8, śruba T8, 3 wałki (2×500 przód, 1×480 tył), płyta górna (4× M5×16), obejmy 6× M4×25 + nakrętki **[?]**, płyta silnika (4× M5×14), silnik Z (4× M3×8), sprzęgło.
- Kolejność: płyta dolna → 608 w gnieździe Ø22 → pierścień, śruba T8, pierścień → wałki → **tu nałożyć wózek (krok 3)** → płyta górna → mocowanie silnika → silnik i sprzęgło (po ok. 12,5 mm na wale i śrubie).
- Kontrola: wałki w gniazdach do dna (10 mm); wózek przesuwa się ręką przez cały skok bez oporu **zanim** dociągniesz obejmy i płyty; śruba bez bicia; pierścienie bez luzu osiowego, ale nie ściskają łożyska na sztywno.
- Typowy błąd: dociągnięcie płyt przed ustawieniem wałków równolegle.
- Ryzyko: u góry śruby nie ma łożyska (tylko sprzęgło); oś Z może opadać po wyłączeniu zasilania (STATUS P8).

![Obejmy wałków](img/montaz_obejmy.jpg)
*Obejmy wałków na płycie dolnej (zrzut z wcześniejszej wersji modelu).*

![Dół śruby](img/montaz_sruba_dol.jpg)
*Śruba T8: pierścień – 608 – pierścień.*

## 3. Wózek
- Części: wózek, 6× SCS8UU, 16× M4×12 (przód), 8× M4×30 (tył), nakrętka T8 + 4× M3×8.
- Bloki przykręcić lekko, nasunąć na wałki (od góry, przed płytą górną), śrubę T8 wkręcić przez nakrętkę, ustawić wózek nisko, dociągać po jednym bloku, sprawdzając ruch.
- Kontrola: czy M4×12 nie dobija do dna gwintu w bloku **[?]**; przy Z = +164 góra bloku ma 1 mm do płyty górnej; dół bez styku z obejmami.
- Typowy błąd: dociągnięcie 24 śrub poza wałkami — 6 łożysk na 3 wałkach się zaklinuje.

![Wózek na prowadnicach](img/montaz_wozek_prowadnice.jpg)
*Wózek nasuwany na prowadnice (render z filmu projektu).*

![Wózek i przekładnia](img/montaz_wozek.jpg)
*Wózek z blokami i przekładnią J1 (bryła wózka ze starszej wersji).*

## 4. Przekładnia J1 (cykloida 20:1)
- Części: obudowa dolna i górna, wał wejściowy (2), krzywki a-b i a-c, tarcze a, b, c, 20 kołków Ø4×30, 3× 6704 (krzywki), 2× 6704 (wejście), 2× 6808, wał wyjściowy (2), Komponent14, 8 słupków, Dystans_Osi, łożysko oporowe, silnik J1 (4× M3×12), 4× M3×30 i 4× M3×32 + 8 nakrętek.
- **[?]** Kolejność wewnętrzna nie jest opisana w raportach — złożyć wg przekroju w modelu, najpierw na sucho.
- Do wózka: 3× M4×50 + 1× M4×55 (w miejscu uchwytu peszla) + 4 nakrętki M4 (brak w modelu).
- **[?]** 4 słupki dystansowe na śrubach M4 mają w STEP v1 otwór Ø3,3 — sprawdzić na części i rozwiercić do 4,3.
- Kontrola: wał wejściowy obraca się ręką bez zacięć; 20 obrotów wejścia = 1 obrót wyjścia; luz kątowy zapisać.
- Typowy błąd: krzywki zamienione lub bez przesunięcia faz; kołki wciśnięte na skos.

## 5. Człon 1
- Części: AX2_BTM, AX2_TOP, AX2_CVR, Docisk_J1, Komponent13/14, łożysko oporowe, 2× 6808, koło 16T, pasek 200 mm, silnik J2 (4× M3×30), M8×100 + nakrętka samohamowna + podkładka, uchwyt krańcówki J2, 2× M3×30 + 4× M3×45 + 6 nakrętek, 4 śruby kołnierza J1 **[?]**.
- Kołnierz J1 (wał wyjściowy → człon 1, promień 12,5 mm): **śrub nie ma w modelu**; dobrać na częściach.
- M8 od góry (gniazdo sześciokątne, bez podkładki pod łbem), podkładka pod nakrętką; wystaje ok. 2,6 mm. Nakładkę (14) przykleić na łeb.
- **Pasek J2 i 6808 włożyć przed zamknięciem płyt** (pasek zamknięty). Koło J2 należy do członu 2 i siedzi między łożyskami członu 1.
- **[?]** 2 śruby przy y = −104,5 idą też przez uchwyt krańcówki J2 — sprawdzić, czy M3×45 sięga nakrętki (prawdopodobnie M3×50).
- Kontrola: J1 obraca się bez luzu osiowego i bez styku w zakresie modelu −108,5…+110° (program: −105,5…+107°, config.h).
- Typowy błąd: przeciągnięcie M8 na drukowanych częściach i łożysku oporowym.

![Napęd J2](img/montaz_naped_J2.jpg)
*Silnik w fasolkach, 16T i koło 60T. Zrzut v9: w osi łeb śruby M8; w v25 jest tam rurka M10×1.*

![Listwy](img/montaz_listwy.jpg)
*Listwy członu 1 po obu stronach silnika J2.*

## 6. Oś J2
- Części: koło J2 60T, rurka M10×1 (96 mm), 2 nakrętki niskie M10×1, 2 podkładki 10,5/18×1,2, Docisk_J2, 4× M3×50 (od dołu przez AX3_BTM).
- W częściach wydrukowanych wcześniej: Ø10,2 w Docisk_J2, AX3_TOP, AX3_BTM, szczelina 9×14 w AX3_BTM, wycięcie w rogu okna AX3_TOP — **dopiero po pomiarze wtyczek**.
- **[?]** M3×50 kończą się w ślepych otworach Ø3,6 koła J2 (bez gniazd nakrętek) — sposób mocowania (gwintowanie / wkładki) ustalić przed skręceniem.
- Kontrola: brak luzu kątowego między kołem J2 a członem 2; obrót lekki; zakres modelu −120…+117° (program: −114…+117°).
- Typowy błąd: nakrętki dociągnięte tak, że łożyska stawiają opór; ostra krawędź rurki tnąca izolację.

## 7. Człon 2 i oś J3
- Części: AX3_BTM/TOP/CVR, 2× 6808, koło J3 60T (z 4 wkładkami), koło 16T, pasek 200 mm, silnik J3 (4× M3×30), kołek krańcówki J2, 2× M3×30 + 4 szt. M3×35…45 **[?]**, 6 nakrętek.
- Pasek i łożyska przed zamknięciem płyt.
- Naciąg obu pasków: silnik przesuwać w fasolkach; rozstaw nominalny ok. 60,4 mm. Kontrola: pasek nie przeskakuje przy przytrzymaniu koła ręką.
- **[?]** Śruby tacy, komina i pokrywy J3 w modelu stoją w osi śrub przelotowych — użyć jednej dłuższej śruby przez język osłony; długość zmierzyć na częściach. Osłony zakładać dopiero po kroku 9.
- Typowy błąd: zbyt napięty pasek (opory na 6808); wkręt koła 16T nie na spłaszczeniu wału.

## 8. Krańcówki
- Z: na ściance płyty dolnej. J1: uchwyt na wózku (2× M3 + wkładki). J2: uchwyt pod AX2_BTM, wyzwalacz — kołek na członie 2. J3 nie ma krańcówki.
- **[?]** Śrub do samych modułów nie ma w modelu (uchwyt J2: otwory Ø2,6).
- Styk NC (S_Z, S_J1, S_J2 wg WIRING.md). Kontrola miernikiem: przełącza **przed** zderzakiem mechanicznym, przy ręcznym przesuwaniu osi.
- Typowy błąd: podłączenie NO zamiast NC — przerwany przewód nie zatrzyma osi.

## 9. Przewody (najpierw przewlec, potem zaciskać)
XH/PH/Dupont nie przejdą przez zamknięte ogniwa, peszel i rurkę. Żyły opisać na obu końcach przed przewleczeniem.

1. Od złączy XR w podstawie po spodzie ramy i słupku; silnik Z i krańcówka Z osobno.
2. Przez prowadnik (15 ogniw, zamknięte); uchwyty po wydrukowaniu (stały na słupku M5×10, ruchomy 2× M3×10 na wózku).
3. Na wózku kończą się silnik J1 i krańcówka J1.
4. Peszel Ø13 → tuleja w pokrywie J1 → klips. Dalej: silnik J2, J3, serwo, krańcówka J2.
5. Człon 1 listwami; kończą się silnik J2 i krańcówka J2. Silnik J3 i serwo (7 żył) przez rurkę J2 do tacy i członu 2 (klipsy klejone).
6. Serwo przez otwór koła J3 (Ø8,5) z pętlą zapasu.

- Próba przed osłonami: zasilanie silników odłączone, ręcznie J1, J2, J3 od końca do końca; ciągłość każdej żyły przez 500 wolnych cykli; obejrzeć izolację. Nie ściskać opaską w peszlu, rurce J2 ani osi J3.
- Kontrola: przy Z = −104 i +162 pętla prowadnika swobodna.
- Typowy błąd: za krótka pętla w osi J3 lub J1.

![Przekrój osi](img/montaz_przekroj_osi.jpg)
*Droga przewodów przez osie J1, J2, J3.*

![Mapa przewodów](img/montaz_przewody.jpg)
*Wszystkie 8 wiązek.*

## 10. Chwytak
- Części: kołnierz, korpus, pokrywa, zębatka, 2 wózki, 2 palce, 2 nakładki TPU, MG90S + orczyk przycięty do R5,2, śruby z BOM (chwytak).
- Kolejność: serwo z góry do korpusu (2 wkręty M2×8, 2 podkładki 2 mm — nie ma ich w modelu, zrobić lub kupić) → orczyk w zębatkę, zębatka na wielowypust, śruba od dołu → wózki od dołu (oba na X = 10) → pokrywa (4× M3×8) → palce (4× M3×6) → nakładki. Osobno kołnierz do koła J3 (4× M3×10 od dołu), potem korpus na stopki (2× M3×10 od góry, klucz L).
- **[?]** Przed założeniem orczyka ustawić serwo w kąt odpowiadający X = 10 (wartość z firmware nie sprawdzona).
- Kontrola: szczęki ±10 mm symetrycznie, bez dobijania; serwo nie brzęczy w skrajach; model: przy Z = −104 najniższy punkt 8,35 mm nad stołem. Potem `GRIPPER_MOUNTED` 1 w `src/main/config.h`.
- Typowy błąd: za długa śruba w gnieździe wózka (wkładka maks. 5 mm); druk przed pomiarem serwa.

![Chwytak rozstrzelony](img/montaz_chwytak.jpg)
*Kolejność warstw chwytaka.*

## Pierwsze uruchomienie
Procedura elektryczna wg [WIRING.md](WIRING.md). Ramię rozprostowane (złożone może kolidować: J1/J2 przy |J2| bliskim zakresu), małe prędkości, E-STOP w ręku, najpierw krańcówki, potem po jednej osi.
