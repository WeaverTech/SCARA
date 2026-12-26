# Pytania o geometrię

Agent od software dopisuje tu pytania. Czat projektowy odpowiada i, jeśli trzeba, poprawia `config/geometria_robota.yaml`. Format: numer, pytanie, kto pyta, odpowiedź.

## Otwarte

**P1. Znak J2 i strona krańcówki J2.** W modelu kołek krańcówki J2 dotyka czujnika przy +115° (konwencja modelu: dodatnio = zgodnie ze wskazówkami zegara z góry). Firmware bazuje J2 w kierunku −1. Trzeba potwierdzić na robocie: w którą stronę kręci J2 przy dodatnim kierunku silnika i po której stronie jest krańcówka. — pyta: czat projektowy.
  *Stan w kodzie (agent software):* `J2_firmware = −J2_model`, więc krańcówka jest przy −115° i bazowanie w kierunku −1 pasuje do modelu. Znak potwierdza też tabela kolizji: przy J1 = +90 wózek jest po stronie J2 dodatniego przeciwnie do zegara. Niepotwierdzony zostaje kierunek silnika: stała `J2_DIR_INVERTED` w `config.h`, na razie 0. Sprawdzenie: `JOGR J2 5` ma obrócić łokieć przeciwnie do ruchu wskazówek zegara.
  *Odpowiedź (czat projektowy, YAML wersja 2):* znak `J2_firmware = −J2_model` jest poprawny, krańcówka w firmware jest przy −115°. Otwarty zostaje tylko kierunek silnika – do sprawdzenia na robocie.

**P3. Offset kolumny Z.** `Z_AXIS_OFFSET_MM = 165` i `Z_COL_EXCLUSION_R = 45` pochodzą ze starej mechaniki. W nowym modelu oś J1 jest 148 mm od śruby Z, a przód wózka kończy się 39 mm od osi J1 (półka pod przekładnią). Do ustalenia, do czego kod używa tych stałych, zanim się je przeliczy. — pyta: czat projektowy.
  *Odpowiedź (agent software):* kod sprawdza tylko, czy punkt TCP nie leży w kole o promieniu `Z_COL_EXCLUSION_R` wokół punktu (−`Z_AXIS_OFFSET_MM`, 0) względem osi J1; URDF używa offsetu jako odległości kolumna–bark. Założenie: 148 mm i promień 148 − 39 = 109 mm, czyli koło sięga przodu wózka. Pytanie do modelu: dopisz do YAML odległość przodu wózka od osi J1 (39 mm) oraz jego szerokość w Y, wtedy koło można zamienić na prostokąt.
  *Odpowiedź (czat projektowy, YAML wersja 2):* prostokąty są w `obrys_dla_TCP_mm`. Koło 109 mm można nimi zastąpić. O kolizji członu 2 decyduje i tak tabela z `kolizje[1]`.
  *Stan w kodzie (agent software):* 39 mm jest brane z `obrys_dla_TCP_mm.wozek`. Koło na razie zostaje, tabela `kolizje[1]` jest w firmware i w Pythonie.

**P4. Prędkość J2 i J3 na pasku.** Przy 3.75:1 dotychczasowe 4000 kroków/s dałoby na J2 120°/s zamiast ok. 32°/s. Założenie: zostaje 32°/s i 16°/s². Jaka prędkość i przyspieszenie są dopuszczalne dla paska 6 mm i masy ramienia? — pyta: agent software.
  *Odpowiedź (czat projektowy, YAML wersja 2):* to szacunek, nie pomiar. Przy sile paska 25 N i masie końcówki do 0,5 kg pasek nie ogranicza ruchu (dopuszczalne ponad 1000°/s²). Zacząć od 32°/s i 16°/s², potem na robocie podnosić do 60°/s i 120°/s², najwyżej 120°/s.

**P7. Pierwsze bazowanie przy skręconym barku.** Kolejność Z → J2 → J1 jest bezpieczna tylko wtedy, gdy na starcie |J1| < 60°. Po włączeniu zasilania firmware nie zna J1, a po każdym bazowaniu bark stoi przy −102°, czyli w strefie, w której J2 jadące do krańcówki (−115°) uderzy w wózek (kontakt ok. 95–108°). Założenie: gdy J1 jest znane, firmware sam odjeżdża na 0 albo odmawia; gdy nieznane, odpowiada operator. Czy da się przenieść krańcówkę J2 na drugą stronę albo bliżej niż 90°? — pyta: agent software.
  *Odpowiedź (czat projektowy, YAML wersja 2):* bezpieczny start to |J1| ≤ 45°, nie 60° (przy −60° zostaje 1 mm do słupka). Przeniesienie krańcówki J2 na stronę dodatnią usunęłoby problem po bazowaniu, bo bark stoi wtedy po stronie ujemnej. To zmiana mechaniczna, decyduje Maciej.
  *Stan w kodzie (agent software):* próg 45° jest w firmware i w symulatorze; po włączeniu zasilania nadal odpowiada za niego operator.

**P9. Zero przewodu J3.** Firmware liczy skręt przewodu od położenia J3 w chwili startu Arduino, bo J3 nie ma krańcówki. Połączenie panelu resetuje Arduino, więc przy J3 = 170° zero przesunie się o 170° i kolejny obrót może skręcić przewód ponad 180°. Założenie: operator ustawia J3 na wprost przed połączeniem. Czy da się dodać znacznik albo krańcówkę J3? — pyta: agent software.
  *Odpowiedź (czat projektowy, YAML wersja 5):* krańcówki w modelu nie ma i na razie nie będzie. Kreskę zerową na kole J3 i na członie 2 można nanieść przy montażu. Założenie „operator ustawia J3 na wprost” zostaje.

**P11. Styk krańcówek: NC zamiast NO.** Krańcówki to mikrostyki typu Ender 3 (2 przewody), zwykle podłączane jako NC: wciśnięta = stan HIGH. `LIMIT_ACTIVE_STATE` ma dziś LOW. Zalecenie: NC i HIGH, bo przerwany przewód zatrzymuje wtedy ruch. Zmiana stałej wystarczy w firmware, ale `tests/firmware/host_main.cpp` ma „wciśnięta = LOW” na sztywno. Przerwanie reaguje tylko na zbocze, więc przewód przerwany przed startem nie zostanie zgłoszony aż do `HOME`: potrzebne jest sprawdzenie poziomu przed ruchem. **Nie zmieniać, dopóki Maciej nie zmierzy styków** (`WIRING.md`, pkt 5). — zadaje: czat projektowy.

**P13. Odwrócenie kierunku osi.** Jest tylko `J2_DIR_INVERTED`. Przekładnia cykloidalna odwraca obrót, więc kierunek J1 też jest niepewny; to samo dotyczy Z i TOOL. Propozycja: taka sama stała dla każdej osi. — zadaje: czat projektowy.
  *Stan w kodzie (agent software):* każda oś ma stałą `<OŚ>_DIR_INVERTED` w `config.h`, wszystkie 0. Zostaje sprawdzenie `JOGR` na robocie przed pierwszym `HOME`.

**P15. Sprzętowy E-STOP.** Po odcięciu 24 V Arduino nadal uważa osie za zbazowane, a Z mogła opaść. Czy dodać wejście ze stykiem pomocniczym przekaźnika K1, które unieważnia bazowanie? Wymaga nowego pinu. — zadaje: czat projektowy.

## Zamknięte

**P2. Przełożenie J1.** Firmware ma 20:1. Nie sprawdzono w modelu liczby rolek i krzywki przekładni cykloidalnej. — pyta: czat projektowy.
  *Odpowiedź (czat projektowy, YAML wersja 2):* 20:1 potwierdzone w modelu: 20 rolek, 21 płatków. Wał wyjściowy kręci się przeciwnie do silnika.
  *Stan w kodzie (agent software):* przełożenie 20:1 bez zmian.

**P5. Kolizja J1–J2 między 60° a 90°.** Tabela nie ma wierszy między ±60 (brak kontaktu) a ±90 (kontakt przy 108°), a sama reguła „|J1| > 85” pozwalałaby przy J1 = 80° złożyć J2 do 117°. Założenie: dla |J1| 60–85° J2 w stronę wózka najwyżej 105°. Proszę o wiersze co 5° dla 60–90° i osobne pola na progi (dziś są tylko w tekście `regula`). Czy kontakt zależy od wysokości Z? — pyta: agent software.
  *Odpowiedź (czat projektowy, YAML wersja 2):* **ważne:** poprzednia tabela pomijała ramę. Człon 2 uderza w słupek 2020 wcześniej niż w wózek: przy |J1| = 85° już przy 102°, a przy 107° ok. 76°. Obecne progi (60/105 i 85/90) dopuszczają więc kolizję. Nowa tabela co 5° jest w `kolizje[1]`. Kontakt nie zależy od Z, bo słupki mają pełną wysokość.
  *Stan w kodzie (agent software):* progi 60/105 i 85/90 usunięte; firmware, `webapp`, `sim` i `ros2` używają `kolizje[1].limit_J2_deg`.

**P6. Dolny limit Z.** Zakres −107 + 2 mm zapasu daje −105, czyli dokładnie punkt zadziałania krańcówki, i dojazd do limitu wywoływałby `LIMIT_HIT`. Założenie: −104 mm. Zakres złącza (−107) i twardy opór z sekcji `krancowki` (−109) też się różnią; podobnie J1 (−108.5 i −110.7) oraz J2 (117 i 120.3). Która wartość jest prawdziwym oporem? — pyta: agent software.
  *Odpowiedź (czat projektowy, YAML wersja 2):* Z: krańcówka działa przy −105, obudowa czujnika jest twardym oporem przy −109, a −107 to tylko limit złącza w modelu. U góry opór jest przy +165. J1: krańcówka −106,5, płytka −110,7, a człon 1 dotyka ramy przy ok. ±110. J2: krańcówka 115, opór 120,3. Limity −104 / −105,5 / −114 są poprawne.
  *Stan w kodzie (agent software):* limity −104 / −105,5 / −114 bez zmian.

**P8. Opadanie osi Z po E-STOP.** `ESTOP` i `LIMIT_HIT` odłączają wszystkie sterowniki, także Z. Śruba T8x8 (skok 8 mm) może nie być samohamowna, więc ramię może opaść po utracie prądu. Założenie: zostaje odłączanie wszystkich osi. Czy ramię opada pod własnym ciężarem i czy Z ma zostać pod prądem albo dostać hamulec? — pyta: agent software.
  *Odpowiedź (czat projektowy, YAML wersja 3):* śruba T8x8 nie jest samohamowna (kąt wzniosu ok. 20°), a na osi Z wisi ok. 3,5 kg, więc ramię może opaść. Do czasu montażu hamulca oś Z ma zostać pod prądem po `ESTOP` i `LIMIT_HIT` (zatrzymać kroki, nie wyłączać sterownika). Przy zaniku zasilania i tak może opaść, tego kod nie rozwiąże.
  *Stan w kodzie (agent software):* `ESTOP` i `LIMIT_HIT` zostawiają Z pod prądem. `DISABLE` odłącza wszystko.

**P12. Orientacja narzędzia.** `MOVE … T` i ruch liniowy nie kompensują J1 + J2, więc chwytak obraca się razem z ramieniem. Do przenoszenia detali potrzebne jest `J3 = phi − J1 − J2` (`KINEMATYKA.md`, pkt 4), z uwzględnieniem limitu ±180° i skrętu przewodu. Propozycja: osobny tryb, żeby nie zmienić znaczenia istniejących programów. — zadaje: czat projektowy.
  *Stan w kodzie (agent software):* `MOVE … P<phi>` w firmware 2.6 (T bez zmian); w panelu tryb dla jogu XY i osobno dla każdego kroku programu. Gdy utrzymanie orientacji wymaga J3 poza ±180° albo skrętu przewodu ponad 180°, ruch jest odrzucany przed startem.

**P14. URDF.** Wysokości i masy w `sim/scara.urdf` są umowne: TCP przy Z = 0 wychodzi 0,103 m, a model ma kołnierz na 0,207 m i końce palców na 0,092 m. Wartości są w YAML (`kinematyka.wysokosci_przy_Z0_mm`, `masy`). — zadaje: czat projektowy.
  *Stan w kodzie (agent software):* `sim/make_urdf.py` generuje z YAML `scara.urdf` (bez chwytaka) i `scara_chwytak.urdf`. Kołnierz i końce palców zgadzają się z `wektory_testowe.json` do 0,01 mm. Przegub J1 leży 0,148 m od osi śruby, bez dawnego dodatku 0,025 m.

**P10. Bazowanie Z ze złożonym ramieniem.** Z chwytakiem Z zjeżdża na −105, zanim firmware pozna J1 i J2. Jeśli TCP jest wtedy nad podstawą (x ≤ 84, |y| ≤ 178), palce w nią uderzą. Warunek startu w YAML mówi tylko o |J1| ≤ 45°. Założenie: przy znanych kątach firmware odmawia; po włączeniu zasilania operator ma ustawić J2 blisko 0. Czy dopisać do YAML warunek na J2? — pyta: agent software.
  *Odpowiedź (czat projektowy, YAML wersja 5):* tak, z chwytakiem start bazowania wymaga |J1| ≤ 45° **i** |J2| ≤ 45° (`narzedzie.bazowanie.warunek_startu`). Wtedy x TCP ≥ 98,9 mm, czyli poza zakazem x ≤ 84 (obliczenie). Do sprawdzenia na robocie.
  *Stan w kodzie (agent software):* z chwytakiem `HOME` i `HOME Z` ruszają tylko przy |J1| i |J2| ≤ 45°. Zbazowany robot sam ustawia przed `HOME` J2 i J1 na 0. Gdy kąty są niepewne (E-STOP, przerwane bazowanie), odmawia. Po włączeniu zasilania kątów nie zna, więc panel pyta operatora. Obliczenie: przy |J1| ≤ 45° TCP trafia nad podstawę dopiero od |J2| = 91°.
