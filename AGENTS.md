# SCARA — jak kontynuować pracę

Ten plik jest dla kolejnego agenta (albo człowieka), który otwiera repozytorium bez historii czatu.

## Gałąź

Źródłem prawdy jest **`main`**. Jest tu firmware, panel webowy, symulacja, CAD v1 i propozycja osi Z v2.

Gałęzie `cursor/*` to kolejne sesje agentów. Ich treść albo już jest w `main`, albo została świadomie odrzucona, bo była starsza i sprzeczna (inne piny, robot bez łokcia, inne stałe). Lista: [`docs/HISTORY.md`](docs/HISTORY.md).

Nie rób tego:

- nie szukaj „prawdziwego” projektu na innej gałęzi i nie otwieraj ponownie PR #1–#4 (zamknięte, starsze i sprzeczne z `main`),
- nie odtwarzaj `src/main.ino` ani `src/config.h` z korzenia `src/` (aktualny szkic to `src/main/`).

Nową pracę commituj na gałęzi od **aktualnego `main`** i otwieraj PR do `main`.

## Geometria nowej mechaniki

Dane mechaniczne robota w wersji z modelu Fusion `SCARA_FRAME_V3` są w [`config/geometria_robota.yaml`](config/geometria_robota.yaml); zasady w [`docs/GEOMETRIA.md`](docs/GEOMETRIA.md). Ten plik aktualizuje czat projektowy. Agent od software przenosi wartości do kodu i zadaje pytania w [`docs/pytania_geometria.md`](docs/pytania_geometria.md). Gdzie YAML i sekcja niżej się różnią, dla nowej mechaniki obowiązuje YAML.

## Zanim zmienisz liczby

Przeczytaj [`docs/STATUS.md`](docs/STATUS.md). Liczby mechaniczne bierz tylko z [`config/geometria_robota.yaml`](config/geometria_robota.yaml), a nie z `cad/v1/SCARA.step` (L1 ≈ 170 mm, pasek na osi Z) ani ze starszych opisów (J2 14:1).

Python (`webapp/`, `sim/`, `ros2/`) wczytuje je z YAML przez `webapp/backend/geometry.py`. Ręcznie przepisany jest tylko [`src/main/config.h`](src/main/config.h). `sim/scara*.urdf` generuje `python3 sim/make_urdf.py` (uruchom po zmianie YAML). Zgodność pilnują testy. Piny, prędkości, `ELBOW_PRESENT` i wersja `SCARA-FW 2.6` są w `config.h`.

Miejsca oparte na założeniu mają komentarz `TODO geometria Pn` (`grep -rn "TODO geometria"`), a pytania są w [`docs/pytania_geometria.md`](docs/pytania_geometria.md).

`cad/v2/` to wcześniejsza propozycja mechaniczna, zastąpiona przez model V3. Nie przepisuj pod nią firmware.

## Mapa

| Katalog | Rola | Wejście |
| --- | --- | --- |
| `src/main/` | firmware Mega 2560 | `config.h`, `main.ino`, kroki: `motion.h` |
| `webapp/` | GUI teach pendant, FastAPI, port `sim` | `webapp/README.md` |
| `host/` | klient szeregowy | `host/README.md` |
| `sim/` | FK/IK, URDF, PyBullet | `sim/README.md` |
| `ros2/scara_ros/` | driver ROS 2 Jazzy, launch, rosbag | `ros2/scara_ros/README.md` |
| `cad/v1/` | STEP i rendery zbudowanego modelu | `cad/README.md` |
| `cad/v2/` | model CadQuery nowej osi Z, sztywność, rendery | `cad/v2/README.md` |
| `cad/v3/` | siatki 3D aktualnego robota (GLB, STL), 5 ruchomych części | `cad/v3/README.md` |
| `tests/firmware/` | `main.ino` na PC (g++) z atrapą sprzętu | `test_firmware.py` |
| `tests/avr/` | skompilowany szkic w simavr: czy Mega nadąża z krokami | `test_avr_timing.py` |
| `docs/` | stan, okablowanie, historia | `docs/README.md` |

Kinematyka w milimetrach jest zdublowana: `sim/kinematics.py` (metry) i `webapp/backend/kinematics_mm.py` (milimetry). Stałe obu pochodzą z tego samego loadera YAML.

## Jak sprawdzić, że nic się nie rozsypało

`pip install -r webapp/requirements.txt numpy pytest httpx2` (`httpx2` wymaga klient testowy FastAPI).

```bash
cd webapp && python3 -m pytest tests/ -q
cd sim    && python3 -m pytest -q
cd cad/v2 && python3 -m pytest -q test_stiffness.py
cd ros2/scara_ros && python3 -m pytest -q test/test_protocol.py   # bez ROS
cd host && python3 -m pytest -q
python3 -m pytest -q tests/firmware   # z katalogu głównego, wymaga g++
```

Pełny test pakietu ROS 2 (`colcon test --base-paths ros2`) wymaga ROS 2 Jazzy; CI robi go w kontenerze `ros:jazzy-ros-base`.

To samo, plus kompilację `src/main` na Mega 2560 (`arduino-cli`, Servo) i test czasu kroków na symulowanym procesorze (`tests/avr`, simavr), robi CI w `.github/workflows/ci.yml` przy każdym pushu na `main` i przy każdym PR. Kolejne zadania są w [`docs/ROADMAP.md`](docs/ROADMAP.md).

Model 3D v2 (`cad/v2/z_gantry_v2.py`, `render.py`) potrzebuje CadQuery i PyVista z `cad/v2/requirements.txt`. Sam test sztywności ich nie wymaga. Ramię w eksporcie STEP jest wczytywane z `cad/v1/SCARA.step`.

Panel bez robota: `uvicorn backend.main:app --host 127.0.0.1 --port 8000` w `webapp/`, w GUI port `sim`.

## Język i styl zmian

Użytkownik pisze po polsku — odpowiadaj po polsku. Istniejące komentarze w kodzie są po polsku, zwykle bez ogonków. Nowe dokumenty w `docs/` i ten plik są po polsku z ogonkami.

Nie dorzucaj drugiego README z tą samą treścią. Aktualizuj `docs/STATUS.md`, kiedy zmienia się to, co jest zbudowane, albo kiedy któraś niespójność zostaje zmierzona i rozstrzygnięta.
