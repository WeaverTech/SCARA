# Kinematyka i symulacja SCARA

Modul opisuje pelna kinematyke robota (model URDF), analityczna kinematyke
prosta/odwrotna oraz symulacje w PyBullet. Wymiary, przelozenia i limity
`kinematics.py` wczytuje z [`../config/geometria_robota.yaml`](../config/geometria_robota.yaml);
`scara.urdf` i `scara_chwytak.urdf` generuje z niego `make_urdf.py` (uruchom po zmianie YAML;
zgodnosc sprawdza `test_kinematics.py`).
Wartosci sa z modelu, niezmierzone — patrz [`../docs/STATUS.md`](../docs/STATUS.md).

## Zawartosc

| Plik | Opis |
| --- | --- |
| `scara.urdf` | Model URDF (lancuch kinematyczny, limity, wysokosci, masy); `tool_tip` = kolnierz narzedzia. |
| `scara_chwytak.urdf` | To samo z chwytakiem; `tool_tip` = koniec palcow. |
| `make_urdf.py` | Generator obu plikow z YAML. |
| `kinematics.py` | Analityczna FK/IK + mapowanie katow na kroki silnikow. |
| `simulate.py` | Symulacja/wizualizacja w PyBullet (GUI lub headless). |
| `test_kinematics.py` | Testy FK/IK (round-trip, limity, kroki). |
| `requirements.txt` | Zaleznosci Pythona. |

## Model kinematyczny

SCARA z czterema osiami (wszystkie osie obrotowe sa pionowe, +Z):

```
world
  └─(fixed)        base_column        # pionowa wieza z profili 2020
      └─(Z, prismatic)  z_carriage    # sruba T8x8
          └─(shoulder, revolute) link1   # bark,  cykloidalna 20:1
              └─(elbow, revolute)  link2  # lokiec, pasek GT2 60/16
                  └─(tool, revolute) tool_link  # efektor (pasek)
                      └─(fixed) tool_tip         # punkt TCP
```

`world` lezy na osi sruby Z, na wysokosci z = 0 modelu (spod slupkow); blat (`table`) jest
20 mm nizej. Przy Z = 0 kolnierz jest na 0.20735 m, a koniec palcow na 0.09235 m.

Parametry (z YAML):

| Symbol | Wartosc | Opis |
| --- | ---: | --- |
| `z_offset` | 0.148 m | Kolumna -> os barku |
| `L1` | 0.13993 m | Bark -> lokiec |
| `L2` | 0.140000 m | Lokiec -> efektor |
| zakres Z | -0.104–0.162 m | Wzgledem pozycji 0 modelu |
| strefa wykluczenia | R = 0.109 m | Wokol kolumny Z |

## Kinematyka prosta (FK)

Pozycja TCP w ukladzie osi barku:

```
x   = L1·cos(θ1) + L2·cos(θ1+θ2)
y   = L1·sin(θ1) + L2·sin(θ1+θ2)
z   = z_carriage                      (oś prismatic, niezależna)
φ   = θ1 + θ2 + θ_tool                (absolutna orientacja narzędzia)
```

## Kinematyka odwrotna (IK)

Dla zadanego (x, y, z, φ):

```
r²       = x² + y²
cos(θ2)  = (r² − L1² − L2²) / (2·L1·L2)
θ2       = ± acos(cos θ2)             (elbow "up" / "down")
θ1       = atan2(y, x) − atan2(L2·sin θ2, L1 + L2·cos θ2)
θ_tool   = φ − (θ1 + θ2)
z        = z (bezpośrednio)
```

Zwraca `None`, gdy punkt jest poza zasiegiem `|L1−L2| ≤ r ≤ L1+L2`.

## Mapowanie na kroki silnikow (spojne z firmware)

```
J1 bark   (cykloidalna 20:1): (200·16·20)/360 = 177.7778 kroków/°
J2 lokiec (pasek 60/16):      (200·16·3.75)/360 = 33.3333 kroków/°
oś Z (śruba napędowa):        400 kroków/mm
efektor (pasek 60/16):        (200·16·3.75)/360 = 33.3333 kroków/°
```

## Uruchomienie

```bash
cd sim
python3 -m venv .venv && source .venv/bin/activate   # lub virtualenv
pip install -r requirements.txt

# Testy kinematyki
pytest -q

# Demo FK/IK w konsoli
python kinematics.py

# Symulacja bez okna (walidacja URDF + przejazd trajektorii)
python simulate.py --headless --demo

# Symulacja z oknem (wymaga srodowiska graficznego)
python simulate.py --demo
```

> Uwaga: `pybullet` kompiluje sie ze zrodel — na Linuksie wymaga naglowkow
> `python3-dev` oraz kompilatora `g++`/`build-essential`.

## Wykorzystanie w ROS 2 (opcjonalnie)

`scara.urdf` jest standardowym URDF, wiec dziala te z ekosystemem ROS 2:

- wizualizacja: `ros2 launch` + `robot_state_publisher` + RViz2,
- planowanie ruchu: MoveIt 2 (setup assistant wczyta URDF),
- symulacja fizyki: Gazebo (po dodaniu tagow `<gazebo>`).

## Dodanie realnych siatek (mesh) z CAD

Obecnie linki maja geometrie prymitywna (boxy/cylindry) dopasowana wymiarami.
Aby uzyc realnych ksztaltow:

1. W CAD wyeksportuj kazdy czlon do osobnego pliku **STL** (w mm).
2. Umiesc je w `sim/meshes/`.
3. W `make_urdf.py` zamien `<geometry><box .../></geometry>` na
   `<geometry><mesh filename="meshes/link1.stl" scale="0.001 0.001 0.001"/></geometry>`
   (skala 0.001, bo URDF jest w metrach, a STL w mm).

## Status / TODO

- [ ] Potwierdzic L1/L2 pomiarem na robocie (139.93 / 140 mm z modelu).
- [ ] Dodac siatki STL dla lepszej wizualizacji i kolizji.
- [ ] (Opcjonalnie) pakiet ROS 2 + MoveIt 2.
