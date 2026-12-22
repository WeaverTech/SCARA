# Pytania o geometrię

Agent od software dopisuje tu pytania. Czat projektowy odpowiada i, jeśli trzeba, poprawia `config/geometria_robota.yaml`. Format: numer, pytanie, kto pyta, odpowiedź.

## Otwarte

**P1. Znak J2 i strona krańcówki J2.** W modelu kołek krańcówki J2 dotyka czujnika przy +115° (konwencja modelu: dodatnio = zgodnie ze wskazówkami zegara z góry). Firmware bazuje J2 w kierunku −1. Trzeba potwierdzić na robocie: w którą stronę kręci J2 przy dodatnim kierunku silnika i po której stronie jest krańcówka. — pyta: czat projektowy.

**P2. Przełożenie J1.** Firmware ma 20:1. Nie sprawdzono w modelu liczby rolek i krzywki przekładni cykloidalnej. — pyta: czat projektowy.

**P3. Offset kolumny Z.** `Z_AXIS_OFFSET_MM = 165` i `Z_COL_EXCLUSION_R = 45` pochodzą ze starej mechaniki. W nowym modelu oś J1 jest 148 mm od śruby Z, a przód wózka kończy się 39 mm od osi J1 (półka pod przekładnią). Do ustalenia, do czego kod używa tych stałych, zanim się je przeliczy. — pyta: czat projektowy.

## Zamknięte

(brak)
