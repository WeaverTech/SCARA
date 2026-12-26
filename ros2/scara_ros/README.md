# scara_ros — sterownik ROS 2 (Jazzy)

> **In English.** A ROS 2 (Jazzy, `rclpy`) driver for this arm. It wraps the SCARA-FW 2.6 serial protocol and publishes `/joint_states` that match `sim/scara.urdf`. It takes TCP targets on `~/move_to` and exposes `home`, `set_home`, `grip` and `stop` services. A launch file adds `robot_state_publisher` and optional MCAP rosbag recording. The same code runs against the real Arduino or the protocol simulator from `webapp/` (`port:=sim`). Tests: plain pytest for the protocol, and a `launch_testing` integration test (driver → simulator → `/joint_states` → target reached). CI runs both.

Node `scara_driver` łączy firmware SCARA-FW 2.6 z ROS 2. Nie zmienia ani firmware, ani panelu webowego. Port `sim` korzysta z tego samego symulatora protokołu co panel (`webapp/backend/transport.py`), więc całość działa bez robota na stole.

## Interfejs

| Nazwa | Typ | Opis |
| --- | --- | --- |
| `/joint_states` | `sensor_msgs/JointState` | `z_lift` [m], `shoulder`, `elbow`, `tool` [rad], nazwy jak w `sim/scara.urdf`; odpytywanie `STATUS` z częstotliwością `rate_hz` |
| `~/state` | `std_msgs/String` | `IDLE`, `MOVING`, `HOMING`, `NOT_HOMED`, `ERROR` |
| `~/last_error` | `std_msgs/String` | ostatni błąd firmware, np. `OUT_OF_REACH: punkt poza zasiegiem ramienia` |
| `~/move_to` | `geometry_msgs/Point` (sub) | cel TCP w układzie barku: `x`, `y` [m], `z` = oś Z [m], 0 = pozycja 0 modelu (zakres −0.104…0.162); IK liczy firmware (`MOVE`) |
| `~/home` | `std_srvs/Trigger` | `HOME` na krańcówkach (blokujący, do 300 s) |
| `~/set_home` | `std_srvs/Trigger` | `SETHOME`: J1 i Z stoją na krańcówkach, J2 wyprostowane |
| `~/grip` | `std_srvs/SetBool` | `GRIP 1/0` |
| `~/jaw` | `std_msgs/Float64` (subskrypcja) | `JAW`: rozstaw szczęk w metrach, 0–0,040 |
| `~/stop` | `std_srvs/Trigger` | `STOP`; działa także w trakcie `~/home` |
| `~/estop` | `std_srvs/Trigger` | `ESTOP`: natychmiast, odłącza J1, J2 i TOOL (Z zostaje pod prądem); działa także w trakcie `~/home` |
| `~/enable` | `std_srvs/Trigger` | `ENABLE`: załączenie sterowników po `ESTOP` |

Parametry: `port` (`sim` albo np. `/dev/ttyACM0`), `baud` (115200), `rate_hz` (20), `elbow_up` (true), `keep_orientation` (false; `~/move_to` nie obraca wtedy narzędzia razem z ramieniem).

Launch `bringup.launch.py` ma też `gripper:=true`: model `scara_chwytak.urdf`, w którym `tool_tip` to koniec palców, a nie kołnierz.

## Budowanie i uruchomienie

Ubuntu 24.04 + ROS 2 Jazzy, z katalogu głównego repo:

```bash
source /opt/ros/jazzy/setup.bash
sudo apt install python3-serial python3-yaml ros-jazzy-robot-state-publisher ros-jazzy-rosbag2-storage-mcap
colcon build --base-paths ros2
source install/setup.bash

ros2 launch scara_ros bringup.launch.py                       # symulator protokołu
ros2 launch scara_ros bringup.launch.py port:=/dev/ttyACM0    # prawdziwy robot (grupa dialout)
ros2 launch scara_ros bringup.launch.py rviz:=true            # + RViz (TF z robot_state_publisher)
```

Ręcznie:

```bash
ros2 service call /scara_driver/home std_srvs/srv/Trigger
ros2 topic pub --once /scara_driver/move_to geometry_msgs/msg/Point "{x: 0.15, y: 0.05, z: 0.01}"
ros2 topic echo /joint_states
```

## Rosbag: ten sam ruch w symulacji i na robocie

```bash
ros2 launch scara_ros bringup.launch.py record:=true bag_dir:=bags/square_sim
ros2 run scara_ros demo_square          # homing, potem kwadrat 60 mm wokół (180, 0) mm
ros2 bag info bags/square_sim

ros2 launch scara_ros bringup.launch.py port:=/dev/ttyACM0 record:=true bag_dir:=bags/square_real
ros2 run scara_ros demo_square
```

Nagrywane tematy: `/joint_states`, `/tf`, `/scara_driver/state`, `/scara_driver/move_to`, `/scara_driver/last_error`, format MCAP. Uwaga: na prawdziwym robocie `/joint_states` to pozycja, którą firmware **zadał** silnikom krokowym, a nie pomiar. Silniki krokowe działają w otwartej pętli, więc porównanie sim-to-real ma sens dopiero z enkoderami (zadanie 9 w [`docs/ROADMAP.md`](../../docs/ROADMAP.md)).

## Testy

```bash
cd ros2/scara_ros && python3 -m pytest -q test/test_protocol.py     # bez ROS
colcon test --base-paths ros2 && colcon test-result --verbose       # + launch_testing z ROS
```

- `test_protocol.py`: parser `STATUS`, `MOVE`, przeliczenie jednostek, `LineClient` na symulatorze, błędy firmware, zgodność nazw stawów z URDF.
- `test_driver_launch.py`: uruchamia `scara_driver` z `port:=sim`, czeka na `/joint_states`, woła `home` i `grip`, publikuje `move_to` i sprawdza z FK, że stawy dojechały do celu.

## Ograniczenia (świadome)

- Serwis `home` blokuje odpytywanie `STATUS` na czas homingu, tak samo jak firmware. `stop` i `estop` mają osobną grupę callbacków, więc przechodzą od razu.
- `move_to` to temat, a nie akcja: wynik jest w `~/state` i `~/last_error`. Akcja (`FollowJointTrajectory` albo własna) to następny krok, razem z `ros2_control`.
- `SerialTransport` i symulator są brane z `webapp/backend` (`package_dir` w `setup.py`), żeby protokół po stronie PC był w repo w jednym miejscu.
