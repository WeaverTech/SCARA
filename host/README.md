# Host Python dla SCARA

Klient `scara_client.py` komunikuje sie z firmware Arduino Mega
(`../src/main/main.ino`) przez port szeregowy (115200 baud).

## Instalacja

```bash
pip install -r requirements.txt
```

## Protokol

Kazda komenda dostaje jedna linie odpowiedzi `OK[ dane]` lub `ERR KOD opis`.
Po zakonczeniu ruchu kontroler wysyla asynchronicznie `DONE`.
Po resecie kontroler wysyla `READY SCARA-FW 2.6` (tresc z `FW_VERSION` w `config.h`).

| Komenda | Odpowiedz | Opis |
| --- | --- | --- |
| `PING` | `OK PONG` | test lacza |
| `VERSION` | `OK SCARA-FW 2.6 GRIPPER=0\|1` | wersja firmware i `GRIPPER_MOUNTED` z `config.h` |
| `STATUS` | `OK STATE=.. HOMED=.. X=.. Y=.. Z=.. J1=.. J2=.. TOOL=.. SPEED=.. GRIP=.. JAW=.. [TWIST=..]` | pelny stan; `JAW` = rozstaw szczek [mm], `TWIST` = skret przewodu J3, gdy inny niz `TOOL` |
| `HOME [J1\|J2\|Z]` | `OK` / `ERR HOMING_FAIL ...` | homing na krancowkach (bez argumentu: Z, J2, J2 na 0, J1; `HOME J1` wymaga wczesniej `HOME J2`) |
| `SETHOME [J1\|J2\|Z\|TOOL] [wart]` | `OK` | homing reczny: J1 i Z = krancowki z config.h, J2 = 0 (wyprostowane); `SETHOME J2` = krancowka J2; albo podana wartosc |
| `JOGR J1\|J2\|Z\|TOOL <delta>` | `OK` + pozniej `DONE` | jog wzgledny; dziala tez przed homingiem (bez limitow!) |
| `MOVE X<mm> Y<mm> [Z<mm>] [T<deg>\|P<deg>] [E0\|E1]` | `OK J1=.. J2=..` + pozniej `DONE` | ruch IK (E1 = lokiec "up"); wszystkie osie ruszaja i koncza razem. `T` = kat osi TOOL, `P` = orientacja narzedzia J1 + J2 + TOOL wzgledem podstawy (firmware liczy TOOL; `JOINT_LIMIT`, gdy brakuje +-180 st.) |
| `JOG J1\|J2\|Z\|TOOL <wartosc>` | `OK` + pozniej `DONE` | ruch pojedynczej osi |
| `IK X<mm> Y<mm> [E0\|E1]` | `OK J1=.. J2=.. REACHABLE=0\|1` | samo IK, bez ruchu |
| `SPEED <10-100>` | `OK` | globalny procent predkosci osi |
| `GRIP 0\|1` | `OK` | chwytak: 0 = calkiem otwarty, 1 = zamkniety |
| `JAW <0-40>` | `OK` | rozstaw szczek w mm |
| `STOP` | `OK` + pozniej `DONE` | stop z rampa; przerywa tez `HOME` |
| `ESTOP` | `OK` | stop natychmiastowy bez `DONE`; odlacza J1, J2 i TOOL, a Z zostaje pod pradem; przerywa tez `HOME` (potem wymagany HOME) |
| `ENABLE` / `DISABLE` | `OK` | sterowniki TB6600 (`DISABLE` takze Z - ramie moze opasc); `HOME` zalacza je sam, `JOGR` i `SETHOME` przy odlaczonych daja `ERR AXIS_DISABLED` |

Kody bledow: `BAD_CMD`, `NOT_HOMED`, `OUT_OF_REACH`, `EXCLUSION_ZONE`,
`JOINT_LIMIT`, `BUSY`, `LIMIT_HIT`, `HOMING_FAIL`, `AXIS_DISABLED`.

`EXCLUSION_ZONE` oznacza tez strefe kolizji J1-J2 (czlon 2 / slupek ramy): ruch, ktory
by w nia wszedl, jest odrzucany w calosci.

Z chwytakiem (`GRIPPER_MOUNTED 1`) obowiazuja ostrzejsze limity J2, zakaz TCP nad podstawa
przy Z < -88 mm, a `HOME` po bazowaniu Z podnosi os na 0, zanim ruszy J2.

`TOOL` nie moze skrecic przewodu o wiecej niz 180 st. od polozenia J3 przy starcie Arduino.
`SETHOME TOOL` zmienia tylko wspolrzedna, nie to zero.

W trakcie `HOME` firmware reaguje tylko na `STOP` i `ESTOP`: `HOME` konczy sie wtedy
`ERR HOMING_FAIL`, a po nim przychodzi `OK`. Inne komendy dostaja po homingu `ERR BUSY`.
`ERR LIMIT_HIT` jest asynchroniczne (jak `DONE`) i nie jest odpowiedzia na komende.

## Przyklad

```python
from scara_client import ScaraClient

with ScaraClient("/dev/ttyACM0") as robot:
    robot.home()                              # Z -> J2 -> J2 na 0 -> J1
    robot.move(x=200.0, y=50.0, z=20.0)       # IK + ruch, czeka na DONE
    print(robot.status())
    print(robot.solve_ik(150.0, 100.0))       # samo IK w firmware
```
