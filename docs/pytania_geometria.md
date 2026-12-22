# Pytania o geometrię

Agent od software dopisuje tu pytania. Czat projektowy odpowiada i, jeśli trzeba, poprawia `config/geometria_robota.yaml`. Format: numer, pytanie, kto pyta, odpowiedź.

## Otwarte

**P1. Znak J2 i strona krańcówki J2.** W modelu kołek krańcówki J2 dotyka czujnika przy +115° (konwencja modelu: dodatnio = zgodnie ze wskazówkami zegara z góry). Firmware bazuje J2 w kierunku −1. Trzeba potwierdzić na robocie: w którą stronę kręci J2 przy dodatnim kierunku silnika i po której stronie jest krańcówka. — pyta: czat projektowy.
  *Stan w kodzie (agent software):* `J2_firmware = −J2_model`, więc krańcówka jest przy −115° i bazowanie w kierunku −1 pasuje do modelu. Znak potwierdza też tabela kolizji: przy J1 = +90 wózek jest po stronie J2 dodatniego przeciwnie do zegara. Niepotwierdzony zostaje kierunek silnika: stała `J2_DIR_INVERTED` w `config.h`, na razie 0. Sprawdzenie: `JOGR J2 5` ma obrócić łokieć przeciwnie do ruchu wskazówek zegara.

**P2. Przełożenie J1.** Firmware ma 20:1. Nie sprawdzono w modelu liczby rolek i krzywki przekładni cykloidalnej. — pyta: czat projektowy.

**P3. Offset kolumny Z.** `Z_AXIS_OFFSET_MM = 165` i `Z_COL_EXCLUSION_R = 45` pochodzą ze starej mechaniki. W nowym modelu oś J1 jest 148 mm od śruby Z, a przód wózka kończy się 39 mm od osi J1 (półka pod przekładnią). Do ustalenia, do czego kod używa tych stałych, zanim się je przeliczy. — pyta: czat projektowy.
  *Odpowiedź (agent software):* kod sprawdza tylko, czy punkt TCP nie leży w kole o promieniu `Z_COL_EXCLUSION_R` wokół punktu (−`Z_AXIS_OFFSET_MM`, 0) względem osi J1; URDF używa offsetu jako odległości kolumna–bark. Założenie: 148 mm i promień 148 − 39 = 109 mm, czyli koło sięga przodu wózka. Pytanie do modelu: dopisz do YAML odległość przodu wózka od osi J1 (39 mm) oraz jego szerokość w Y, wtedy koło można zamienić na prostokąt.

**P4. Prędkość J2 i J3 na pasku.** Przy 3.75:1 dotychczasowe 4000 kroków/s dałoby na J2 120°/s zamiast ok. 32°/s. Założenie: zostaje 32°/s i 16°/s². Jaka prędkość i przyspieszenie są dopuszczalne dla paska 6 mm i masy ramienia? — pyta: agent software.

**P5. Kolizja J1–J2 między 60° a 90°.** Tabela nie ma wierszy między ±60 (brak kontaktu) a ±90 (kontakt przy 108°), a sama reguła „|J1| > 85” pozwalałaby przy J1 = 80° złożyć J2 do 117°. Założenie: dla |J1| 60–85° J2 w stronę wózka najwyżej 105°. Proszę o wiersze co 5° dla 60–90° i osobne pola na progi (dziś są tylko w tekście `regula`). Czy kontakt zależy od wysokości Z? — pyta: agent software.

**P6. Dolny limit Z.** Zakres −107 + 2 mm zapasu daje −105, czyli dokładnie punkt zadziałania krańcówki, i dojazd do limitu wywoływałby `LIMIT_HIT`. Założenie: −104 mm. Zakres złącza (−107) i twardy opór z sekcji `krancowki` (−109) też się różnią; podobnie J1 (−108.5 i −110.7) oraz J2 (117 i 120.3). Która wartość jest prawdziwym oporem? — pyta: agent software.

**P7. Pierwsze bazowanie przy skręconym barku.** Kolejność Z → J2 → J1 jest bezpieczna tylko wtedy, gdy na starcie |J1| < 60°. Po włączeniu zasilania firmware nie zna J1, a po każdym bazowaniu bark stoi przy −102°, czyli w strefie, w której J2 jadące do krańcówki (−115°) uderzy w wózek (kontakt ok. 95–108°). Założenie: gdy J1 jest znane, firmware sam odjeżdża na 0 albo odmawia; gdy nieznane, odpowiada operator. Czy da się przenieść krańcówkę J2 na drugą stronę albo bliżej niż 90°? — pyta: agent software.

**P8. Opadanie osi Z po E-STOP.** `ESTOP` i `LIMIT_HIT` odłączają wszystkie sterowniki, także Z. Śruba T8x8 (skok 8 mm) może nie być samohamowna, więc ramię może opaść po utracie prądu. Założenie: zostaje odłączanie wszystkich osi. Czy ramię opada pod własnym ciężarem i czy Z ma zostać pod prądem albo dostać hamulec? — pyta: agent software.

## Zamknięte

(brak)
