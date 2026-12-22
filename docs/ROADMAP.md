# Plan prac programistycznych

Lista zadań, które da się zrobić jako osobne, zamknięte kawałki pracy (jedna gałąź, jeden PR, testy). Kolejność to proponowany priorytet. Przy każdym zadaniu jest zaznaczone, czy wymaga robota na stole.

Zasady z [`STATUS.md`](STATUS.md) obowiązują dalej: geometria zmienia się tylko przez `config/geometria_robota.yaml`.

| # | Zadanie | Sprzęt | Dotyka |
| --- | --- | --- | --- |
| 1 | Test spójności stałych — **zrobione** (`tests/firmware`, `sim/test_kinematics.py`) | nie | `sim/`, `webapp/backend/`, `src/main/config.h` |
| 2 | Parser protokołu firmware testowany na PC | nie | `src/main/`, nowy katalog testów |
| 3 | Kalibracja L1/L2 z pomiarów | pomiary | `sim/`, nowy skrypt |
| 4 | Profile prędkości w ruchu liniowym — **częściowo** (osie razem, dłuższe segmenty) | nie | `webapp/backend/interpolation.py` |
| 5 | Import G-code / SVG w panelu | nie | `webapp/` |
| 6 | Wizualizacja 3D w panelu — **zrobione** (`webapp/frontend/view3d.mjs`) | nie | `webapp/frontend/`, `sim/scara.urdf` |
| 7 | Siatki STL w URDF | nie | `sim/meshes/`, `cad/v1/` |
| 8 | Port firmware na Teensy 4.0 | tak | `src/main/` |
| 9 | Enkodery na J1/J2 (pętla zamknięta) | tak | `src/main/`, `webapp/` |
| 10 | Oś Z v2 w firmware | czeka na decyzję | `src/main/config.h`, `cad/v2/` |

## 1. Test spójności stałych

Kinematyka jest w trzech miejscach: `config.h` (mm), `sim/kinematics.py` (m) i `webapp/backend/kinematics_mm.py` (mm), plus `sim/scara.urdf`. Test w Pythonie parsuje `#define` z `config.h` i porównuje L1, L2, limity stawów i przełożenia z modułami Pythona i URDF. Cel: każda przyszła zmiana geometrii, zrobiona tylko w jednym miejscu, wywala CI. Test nie zmienia żadnej liczby.

## 2. Parser protokołu firmware testowany na PC

`main.ino` ma parser komend (`PING`, `MOVE`, `JOG`, `SETHOME`, `GRIP`…) przemieszany z obsługą AccelStepper. Wydzielić parsowanie i walidację (zasięg, limity, strefa kolumny) do nagłówka bez zależności od Arduino, skompilować go `g++` na PC i przetestować tymi samymi przypadkami co `SimulatedTransport` w `webapp/backend/transport.py`. Szkic dalej musi się kompilować na Mega (CI to sprawdza).

## 3. Kalibracja L1/L2 z pomiarów

Skrypt: robot jedzie do N zadanych kątów, użytkownik mierzy pozycję końcówki (kartka milimetrowa albo czujnik), skrypt dopasowuje L1, L2 i przesunięcia zer stawów metodą najmniejszych kwadratów i raportuje rezyduum. To jedyny uczciwy sposób rozstrzygnięcia niespójności 139.9/140 mm vs 170/150 mm. Wynik idzie do `STATUS.md` jako pomiar, a dopiero potem do czterech plików ze stałymi.

## 4. Profile prędkości w ruchu liniowym

Trasa liniowa to segmenty łączone do odchyłki 0,2 mm, a osie jadą wspólnie, ale robot nadal staje po każdym segmencie. Zostało: kolejka ruchów w firmware i profil trapezowy (opcjonalnie S-curve) po długości trasy, tak żeby TCP miał stałą prędkość na prostej i łagodne rozpędzanie, z limitem prędkości stawów przy osobliwości (wyprostowany łokieć).

## 5. Import G-code / SVG w panelu

Podzbiór G-code (`G0`, `G1`, `G4`, `M3/M5` jako gripper albo pisak) albo ścieżki SVG zamieniane na program z punktów. Cała trasa walidowana tak jak teraz (zasięg, limity, strefa kolumny), podgląd na wizualizacji przed startem.

## 6. Wizualizacja 3D w panelu

Zrobione: Three.js w repo, siatki z `cad/v3/glb`, ten sam strumień `STATUS` co widok 2D. Składanie części sprawdza `webapp/tests/test_view3d.py` względem `kinematics_mm.py`.

## 7. Siatki STL w URDF

Wyeksportować człony z `cad/v1/SCARA.step` do STL (CadQuery jest już w `cad/v2/requirements.txt`) i podpiąć w `sim/scara.urdf`. Uwaga: STEP ma ramiona 170/150 mm, a URDF 139.9/140 mm — siatki trzeba podpiąć tak, żeby ta różnica była widoczna, a nie ukryta skalowaniem.

## 8. Port firmware na Teensy 4.0

Wspólny kod, osobny zestaw pinów w `config.h` za `#if defined(__IMXRT1062__)`. Teensy ma logikę 3.3 V, a TB6600 chce 5 V, więc w `docs/WIRING.md` dochodzi 74HCT245. Mega zostaje domyślną płytką.

## 9. Enkodery na J1/J2

Magnetyczne enkodery (np. AS5600 na wyjściu przekładni) do wykrywania zgubionych kroków, potem korekty pozycji. Nowe pole w `STATUS`, nowa flaga błędu w panelu.

## 10. Oś Z v2 w firmware

Zablokowane do czasu wyboru wariantu (zakres J1, skok Z, skok śruby) — opis w [`../cad/v2/README.md`](../cad/v2/README.md).
