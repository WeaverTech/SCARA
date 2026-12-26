# Stan projektu

Data opisu: 2026-12-26. Źródła: [`config/geometria_robota.yaml`](../config/geometria_robota.yaml) (wersja 5, model Fusion `SCARA_FRAME_V3` v25) i kod w repo.

**Kod opisuje nową mechanikę (V3), a jej liczby pochodzą z modelu. Nic nie jest zmierzone, a robot nie był jeszcze uruchamiany z tymi wartościami.** Starsze maszyny (`cad/v1/`, propozycja `cad/v2/`) zostają jako historia.

## Co jest czym

| Warstwa | Stan | Gdzie |
| --- | --- | --- |
| Mechanika V3 (obowiązuje) | Oś Z na trzech wałkach ze śrubą T8x8, bark J1 na przekładni cykloidalnej, **łokieć J2 i efektor J3 na paskach GT2 60/16 (3.75:1)**. Zaprojektowana, niezbudowana: ramię J1–J3 wydrukowane wcześniej, wózek Z i reszta części z pakietu v25 do druku ([`DRUK.md`](DRUK.md), [`MONTAZ.md`](MONTAZ.md), [`BOM.md`](BOM.md)). | `config/geometria_robota.yaml`, `docs/GEOMETRIA.md` |
| Mechanika v1 (poprzednia) | Model Fusion: rama 2020, dwa wałki 8 mm, pasek GT2, dwie przekładnie cykloidalne, trzy NEMA 17 na ramieniu, silnik Z na szczycie wieży. | `cad/v1/SCARA.step`, `cad/v1/ramie.step`, `cad/v1/renders/` |
| Firmware | SCARA-FW 2.6. IK w płaszczyźnie, homing Z → J2 → J2 na 0 → J1, odrzucanie ruchów w strefie kolizji J1–J2, `SETHOME` / `JOGR` bez krańcówek, `SPEED`, chwytak (serwo MG90S). | `src/main/` |
| Panel | Teach pendant w przeglądarce, punkty, programy, interpolacja liniowa, widok 2D i 3D (siatki `cad/v3`), port `sim`. | `webapp/` |
| Klient | Ten sam protokół, bez GUI. | `host/scara_client.py` |
| Symulacja | FK/IK i URDF. Stałe Pythona wczytywane z YAML (`webapp/backend/geometry.py`), URDF pilnowany testem. | `sim/` |
| ROS 2 | Pakiet `scara_ros` (Jazzy): `/joint_states` zgodne z URDF, `move_to`, serwisy `home`/`grip`/`stop`, launch z `robot_state_publisher` i rosbagiem. Sprawdzony na symulatorze protokołu; na robocie jeszcze nie. | `ros2/scara_ros/` |
| Oś Z v2 | Propozycja: 3× wałek 12 mm w trójkącie 140 mm, silnik J1 w środku, śruba T8, zabudowa. Niezbudowana. Firmware jej nie zna. | `cad/v2/` |

Łańcuch kinematyczny, który obsługuje kod: **Z (śruba T8x8) → bark J1 (cykloida 20:1) → łokieć J2 (pasek 3.75:1) → efektor J3/TOOL (pasek 3.75:1)**. Czwarty silnik jest w użyciu. `ELBOW_PRESENT` w `config.h` (`1` = łokieć jest) pozwala pominąć łokieć na czas testów.

## Wartości w kodzie

Kąty w konwencji firmware: J1 i J2 dodatnie przeciwnie do ruchu wskazówek zegara, patrząc z góry. W modelu J2 ma znak odwrotny, więc `J2_firmware = −J2_model`.

| Wielkość | Wartość | Pewność |
| --- | --- | --- |
| L1 / L2 | 139.93 / 140.00 mm | model |
| Przełożenie J1 | 20:1, 177.7778 kroku/° | model: 20 rolek, 21 płatków |
| Przełożenie J2 i J3 | pasek 60/16 = 3.75, **33.3333 kroku/°** | obliczenie; dawne 14:1 i 1:1 są nieaktualne |
| Oś Z | śruba T8x8, 400 kroków/mm | obliczenie |
| Limity J1 | −105.5° … 107° | model minus 3° |
| Limity J2 | −114° … 117° | model minus 3° |
| Limity Z | −104 … 162 mm; **0 to pozycja 0 modelu, nie dół** | model minus 2 mm (góra), 1 mm nad krańcówką (dół, P6) |
| Krańcówki | J1 −106.5° (pin 2), J2 −115° (pin 3), Z −105 mm (pin 18), kod: aktywne LOW, **a mikrostyki Ender 3 są zwykle NC (aktywne HIGH) – zmierzyć przed podłączeniem (P11)** | model; strona i kierunek J2 do sprawdzenia (P1) |
| Strefa kolizji J1–J2 | tabela limitu J2 dla J2 o znaku J1: 120° przy \|J1\| = 50°, 97° przy 85°, 80° przy 100°, 67° przy 110° (co 5°, między wierszami liniowo); poniżej 50° zwykły limit J2 | model, YAML `kolizje[1]`: człon 2 / słupek ramy, 5° zapasu, bez chwytaka i przewodów |
| Strefa kolumny dla TCP | koło R 109 mm wokół śruby (−148, 0) | założenie (P3) |
| Prędkość J2 | ok. 32°/s, jak przed zmianą przełożenia | założenie (P4) |
| Piny krok/kierunek/enable | Z 22/23/24, J1 26/27/28, J2 30/31/32, TOOL 34/35/36 | bez zmian, schemat: `docs/WIRING.md` |
| Wersja firmware | `SCARA-FW 2.6` | doszły `JAW`, `TWIST` i `GRIPPER=` w odpowiedziach |

Ruch, który wszedłby w strefę kolizji, jest odrzucany w całości z `ERR EXCLUSION_ZONE`. Osie ruszają i kończą razem, ale firmware z ostrożności i tak sprawdza najgorszą kombinację kątów między startem a celem (np. gdy silnik zgubi kroki). Część bezpiecznych ruchów trzeba przez to rozbić na dwa, np. po homingu (J1 = −102°) najpierw odjechać barkiem.

**Chwytak A nie jest jeszcze wydrukowany**, więc `GRIPPER_MOUNTED` w `config.h` ma wartość 0. Po założeniu ustaw 1 i wgraj firmware, zanim ruszysz robotem. Zmienia to:

- limity J2 po stronie ramy na tabelę `narzedzie.limit_J2_deg` (np. 89° zamiast 93° przy \|J1\| = 90°),
- przy Z < −88 mm zakaz TCP w prostokącie x ≤ 84, \|y\| ≤ 178 mm, sprawdzany dla całego ruchu,
- bazowanie: Z → Z na 0 → J2 → J2 na 0 → J1, a start tylko przy |J1| i |J2| ≤ 45°.

Kąt zera i kierunek serwa (`JAW_SERVO_CLOSED_DEG`, `JAW_SERVO_DIR`) trzeba ustawić na robocie. J3 nie skręca przewodu o więcej niż 180° od położenia, w którym stało przy starcie Arduino (P9).

`ESTOP` i `LIMIT_HIT` odłączają J1, J2 i TOOL, a Z zostaje pod prądem, żeby ramię nie opadło. `DISABLE` i zanik zasilania nadal odłączają Z.

Kroki generuje przerwanie Timer1 ([`src/main/motion.h`](../src/main/motion.h)) zamiast biblioteki AccelStepper: w pętli głównej Mega nie nadążała z czterema osiami (pomiar w `simavr`, `tests/avr`). `STOP` hamuje z rampą, więc J1 z pełnej prędkości potrzebuje ok. 22° i 2 s. Do zatrzymania w miejscu służy `ESTOP`.

`STOP` i `ESTOP` działają w trakcie ruchu, programu, ruchu liniowego i homingu (sprawdzone na symulatorze i na `main.ino` uruchomionym na PC, nie na robocie). To zatrzymanie programowe: nie działa, gdy zawiesi się komputer, USB albo Arduino, więc nie zastępuje wyłącznika zasilania 24 V.

**Przed pierwszym `HOME` po włączeniu zasilania** ustaw bark tak, żeby |J1| ≤ 45°. Firmware nie zna wtedy kąta J1, a J2 jadące do krańcówki uderzyłoby w słupek ramy (P7).

Punkty i programy zapisane w panelu przed tą zmianą mają starą skalę Z i stare limity. Naucz je od nowa.

Masa ramienia ~3.6 kg użyta w `cad/v2/stiffness.py` jest szacunkiem z objętości STEP (PETG 60%, NEMA 17 = 350 g), nie pomiarem na wadze.

## Oś Z v2 (skrót)

Wcześniejsza propozycja, zastąpiona przez V3 z YAML. Przy wałkach 12 mm, wolnej długości 348 mm i tulejach rozstawionych o 110 mm model belkowy daje około 30× sztywności na przechył i około 370× na skręcanie względem v1. Koszt: z pełną przednią osłoną bark ma około ±87° zamiast ±125° zapisanych w firmware. Szczegóły, BOM i otwarte pytania (skok Z, skok śruby, czy przesunąć J1 przed środek trójkąta) są w [`../cad/v2/README.md`](../cad/v2/README.md).

## Po pomiarze

Najpierw YAML (czat projektowy), potem ręcznie `src/main/config.h`, a URDF przez `python3 sim/make_urdf.py`. Python bierze wartości z YAML sam. Rozjazd wykryją `tests/firmware` i `sim/test_kinematics.py`. Na koniec wpis w tabeli wyżej, że wartość jest zmierzona.
