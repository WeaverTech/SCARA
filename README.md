# SCARA

[![CI](https://github.com/WeaverTech/SCARA/actions/workflows/ci.yml/badge.svg)](https://github.com/WeaverTech/SCARA/actions/workflows/ci.yml) · licencja [MIT](LICENSE)

> **In English.** A desktop SCARA arm I design and build myself: 2020 aluminium frame, a 3D-printed cycloidal shoulder reducer (20:1), belt-driven elbow and tool (GT2 60/16), Z column and a rotating end effector. The repository holds the whole software stack:
> Arduino Mega 2560 firmware (C++, own timer-interrupt step generator and serial protocol, inverse kinematics, homing),
> a browser teach pendant (FastAPI + WebSocket backend, vanilla JS canvas frontend, linear interpolation, point/program storage, built-in protocol simulator so it runs without hardware),
> a ROS 2 (Jazzy) driver package with launch, rosbag recording and launch_testing,
> a Python serial client, a kinematics/URDF/PyBullet simulation and a parametric CadQuery model with a beam-stiffness analysis of the next Z axis.
> Tests run on every push (Python suites + firmware compile for Mega 2560). Documentation is in Polish; planned software work is listed in [`docs/ROADMAP.md`](docs/ROADMAP.md).

Robot SCARA na profilach aluminiowych 2020, z przekładnią cykloidalną na barku, łokciem i efektorem na paskach GT2 60/16 oraz osią Z na śrubie T8x8. Elektronika: Arduino Mega 2560, 4× TB6600, 4× NEMA 17, chwytak (serwo MG90S).

**Pracuj z gałęzi `main`.** Innych gałęzi nie ma. Zamknięte PR-y #1–#4 są starsze i sprzeczne z tym stanem — opis w [`docs/HISTORY.md`](docs/HISTORY.md).

![Maszyna v1](cad/v1/renders/full-machine-2026-06-16.png)

## Od czego zacząć

| Chcę… | Czytaj |
| --- | --- |
| wiedzieć, co jest zbudowane, a co tylko zaproponowane | [`docs/STATUS.md`](docs/STATUS.md) |
| podłączyć sterowniki | [`docs/WIRING.md`](docs/WIRING.md) |
| sterować robotem z przeglądarki | [`webapp/README.md`](webapp/README.md) |
| wołać firmware z Pythona | [`host/README.md`](host/README.md) |
| liczyć kinematykę / URDF | [`sim/README.md`](sim/README.md) |
| sterować robotem z ROS 2 (Jazzy) | [`ros2/scara_ros/README.md`](ros2/scara_ros/README.md) |
| oglądać CAD v1 albo propozycję osi Z v2 | [`cad/README.md`](cad/README.md) |
| wziąć kolejne zadanie programistyczne | [`docs/ROADMAP.md`](docs/ROADMAP.md) |
| kontynuować pracę jako agent | [`AGENTS.md`](AGENTS.md) |

## Mapa katalogów

```text
src/main/     firmware Arduino (config.h + main.ino), SCARA-FW 2.6
webapp/       teach pendant: FastAPI + przeglądarka, jog, punkty, programy
host/         cienki klient szeregowy (pyserial)
sim/          kinematyka, URDF, testy, symulacja PyBullet
ros2/         pakiet ROS 2 scara_ros: driver, launch, rosbag, testy
cad/v1/       model Fusion, który jest w CAD (STEP + rendery)
cad/v2/       propozycja nowej osi Z — nie jest zbudowana i nie jest we firmware
docs/         stan projektu, okablowanie, historia wrzutów
```

Jedno źródło danych mechanicznych: [`config/geometria_robota.yaml`](config/geometria_robota.yaml) (zasady: [`docs/GEOMETRIA.md`](docs/GEOMETRIA.md)). Piny i prędkości są w [`src/main/config.h`](src/main/config.h).

## Uruchomienie

Firmware: Arduino IDE albo `arduino-cli`, płytka **Arduino Mega 2560**, biblioteka **Servo**, szkic [`src/main/main.ino`](src/main/main.ino), 115200 baud. Łokieć da się wyłączyć przez `ELBOW_PRESENT` w `config.h` (nie w `main.ino`).

```bash
# panel webowy (port "sim" = bez robota)
cd webapp && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 127.0.0.1 --port 8000

# testy
cd webapp && python3 -m pytest tests/ -q
cd sim    && python3 -m pytest -q
python3 -m pytest -q tests/firmware        # z katalogu głównego, wymaga g++
cd cad/v2 && python3 -m pytest -q          # bez CadQuery; model 3D wymaga paczek z cad/v2/requirements.txt
```

Szczegóły protokołu (`PING`, `MOVE`, `JOG`, `SETHOME`, `GRIP`) są w [`host/README.md`](host/README.md).

## Stan w jednym akapicie

Kod opisuje mechanikę V3 z modelu Fusion: oś Z na trzech wałkach i śrubie T8x8, bark na przekładni cykloidalnej, łokieć i efektor na paskach 60/16. Wartości są z modelu, niezmierzone, a robot nie był z nimi uruchamiany. Firmware 2.6 umie jechać po kinematyce odwrotnej, homować (albo przyjąć pozycję ręcznie przez `SETHOME`) i gada z panelem webowym. `cad/v1/` i `cad/v2/` to wcześniejsza maszyna i wcześniejsza propozycja osi Z.

![Propozycja v2](cad/v2/renders/v2_enclosed_iso.png)
