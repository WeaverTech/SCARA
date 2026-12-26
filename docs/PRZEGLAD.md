# PRZEGLĄD — sprzeczności, braki, ryzyka (od najważniejszych)

Stan projektu: model v25, robot w tej wersji niezbudowany. Pewność: analiza modelu i raportów; niczego nie sprawdzono na częściach. Szczegóły: [BOM.md](BOM.md), [WIRING.md](WIRING.md), [KINEMATYKA.md](KINEMATYKA.md), [config/geometria_robota.yaml](../config/geometria_robota.yaml).

## Blokuje montaż
1. **Kołnierz J1 bez śrub.** Otwory Ø5,2/6,2 na R12,5, ścisk ok. 92,7 mm, w wale Ø4,4 (STEP v1); render filmu ma walce Ø5 w tym miejscu, które nie są doborem śruby.
2. **Koło J2: 4× M3×50 w ślepych otworach Ø3,6** bez gniazd nakrętek i gwintu w modelu.
3. **Pytanie bez odpowiedzi:** czy płyta dolna, górna, mocowanie silnika Z, uchwyty i kołek krańcówek są już wydrukowane? STL są gotowe (15–20).
4. **Śruby osłon w modelu nie mają w co wejść** (taca, pokrywa J3, komin stoją w osi śrub przelotowych); przy krańcówce J2 M3×45 prawdopodobnie za krótkie.
5. **Pokrywa J1, komin J3, uchwyty prowadnika** czekają na pomiar wtyczek i ogniwa.

## Sprawdzić przed zakupem
6. **Łożyska oporowe:** opisy „40×65”, model Ø65×14, numer 00061535 = 51109 (45×65×14). Zmierzyć. W częściach nie ma też rowka centrującego Ø65.
7. **Słupki przekładni** Ø3,3 na śrubach M4 — nie przejdą bez rozwiercenia. Nakrętek M4 nie ma w modelu.
8. **Nakrętka T8:** rozstaw 11×11 nietypowy dla części sklepowych — porównać przed zakupem (założenie).
9. **Serwo MG90S i orczyk** zmierzyć przed drukiem chwytaka.
10. **Brak w modelu:** łączniki profili, śruby obejm, nakrętki skręcające człony, śruby krańcówek, skrzynka i długości przewodów w skrzynce.

## Ryzyka mechaniczne
11. Oś Z: T8×8 nie jest samohamowna, ramię może opaść bez zasilania (P8 w [pytania_geometria.md](pytania_geometria.md)); u góry śruby brak łożyska.
12. Zapas Z u góry 1 mm (blok – płyta górna); program ogranicza do +162 mm.
13. Rurka J2: ścianka 1,14 mm pod gwintem (szacunek 97 MPa przy 1 kN i 3 Nm, raport 10); nie przeciągać.
14. Przewody: skręcanie w peszlu i rurce, najmniejsze promienie 4,4–4,9 mm (raport 08); próba 500 cykli przed osłonami. Pełnego testu ruchu po v23 nie powtarzano.
15. Złożone ramię uderza w słupek ramy: limity J2 (z chwytakiem i bez) są w YAML i w programie, policzone z siatek co 1–5°, nie sprawdzone na robocie.
16. Uchwyt krańcówki J1 ma małą podstawę (156 mm², wys. 61 mm) — brim. Wózek drukować z naprawionego, szczelnego pliku.

## Niespójności w dokumentach
17. `MONTAZ` i film pokazują miejscami starsze bryły (M8 w J2, wózek przed v25) — rozstrzyga model v25.
18. Zrzuty i STATUS zakładają wydrukowane ramię; raport 04 odchudził AX2/AX3 (`_lekki`), później wróciły pełne — sprawdzić, którą wersję masz.
19. Masy wydrukowanych części to szacunek slicera, nie pomiar; materiał i ustawienia nieznane.

Ceny pokrywają tylko 12 pozycji — suma w BOM nie jest kosztem robota.
