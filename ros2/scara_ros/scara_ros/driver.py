"""Node ROS 2 sterownika SCARA: most miedzy firmware (port szeregowy) a ROS.

Publikuje:
  /joint_states           sensor_msgs/JointState  stawy z URDF (z_lift [m], shoulder/elbow/tool [rad])
  ~/state                 std_msgs/String         IDLE | MOVING | HOMING | NOT_HOMED | ERROR
  ~/last_error            std_msgs/String         ostatni blad firmware ("KOD: opis")

Subskrybuje:
  ~/move_to               geometry_msgs/Point     cel TCP w ukladzie barku: x, y [m], z = os Z [m], 0 = pozycja 0 modelu

Serwisy:
  ~/home                  std_srvs/Trigger        homing na krancowkach (HOME)
  ~/set_home              std_srvs/Trigger        homing reczny (SETHOME): J1 i Z na krancowkach, J2 wyprostowane
  ~/grip                  std_srvs/SetBool        chwytak: true = zamkniety
  ~/jaw                   std_msgs/Float64        subskrypcja: rozstaw szczek [m]
  ~/stop                  std_srvs/Trigger        STOP (dziala takze w trakcie ~/home)
  ~/estop                 std_srvs/Trigger        ESTOP: natychmiast + odlaczenie sterownikow
  ~/enable                std_srvs/Trigger        ENABLE: zalaczenie sterownikow po ESTOP

Parametry:
  port (str, "sim")       port szeregowy albo "sim" (symulator protokolu z webapp/)
  baud (int, 115200)
  rate_hz (double, 20.0)  czestotliwosc odpytywania STATUS
  elbow_up (bool, true)   konfiguracja IK dla ~/move_to
  keep_orientation (bool, false)  ~/move_to nie obraca narzedzia razem z ramieniem
"""

from __future__ import annotations

import math
import rclpy
from geometry_msgs.msg import Point
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64, String
from std_srvs.srv import SetBool, Trigger

from .protocol import JOINT_NAMES, FirmwareError, LineClient, format_move

SIM_PORT = "sim"
SIM_GRIPPER_PORT = "sim-chwytak"


def make_transport(port: str, baud: int):
    """Prawdziwy port albo symulator protokolu z webapp/backend/transport.py."""
    if port in (SIM_PORT, SIM_GRIPPER_PORT):
        from .sim_backend.transport import SimulatedTransport
        return SimulatedTransport(gripper=port == SIM_GRIPPER_PORT)
    from .sim_backend.transport import SerialTransport
    return SerialTransport(port, baud)


class ScaraDriver(Node):
    def __init__(self) -> None:
        super().__init__("scara_driver")
        port = self.declare_parameter("port", SIM_PORT).value
        baud = self.declare_parameter("baud", 115200).value
        rate_hz = self.declare_parameter("rate_hz", 20.0).value
        self._elbow_up = self.declare_parameter("elbow_up", True).value
        self._keep_orientation = self.declare_parameter("keep_orientation", False).value
        self._held_phi = None

        self._client = LineClient(make_transport(port, baud),
                                  on_async_error=self._report_error)
        self._joint_pub = self.create_publisher(JointState, "joint_states", 10)
        self._state_pub = self.create_publisher(String, "~/state", 10)
        self._error_pub = self.create_publisher(String, "~/last_error", 10)
        version = self._client.command("VERSION")
        self.get_logger().info(f"Polaczono z {port}: {version}")

        self.create_subscription(Point, "~/move_to", self._on_move_to, 10)
        self.create_subscription(Float64, "~/jaw", self._on_jaw, 10)
        self.create_service(Trigger, "~/home", self._on_home)
        self.create_service(Trigger, "~/set_home", self._on_set_home)
        self.create_service(SetBool, "~/grip", self._on_grip)
        self.create_service(Trigger, "~/enable", self._on_enable)
        # Osobna grupa: ~/home blokuje swoja grupe na minuty, a STOP ma dojsc od razu.
        urgent = ReentrantCallbackGroup()
        self.create_service(Trigger, "~/stop", self._on_stop, callback_group=urgent)
        self.create_service(Trigger, "~/estop", self._on_estop, callback_group=urgent)
        self.create_timer(1.0 / rate_hz, self._poll_status)

    # ------------------------------------------------------------ status
    def _poll_status(self) -> None:
        try:
            status = self._client.status()
        except FirmwareError as exc:
            self._report_error(exc)
            self._publish_state("ERROR")
            return
        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = list(JOINT_NAMES)
        msg.position = list(status.joint_positions())
        self._joint_pub.publish(msg)
        self._publish_state(status.state if status.homed else "NOT_HOMED")

    def _publish_state(self, state: str) -> None:
        self._state_pub.publish(String(data=state))

    def _report_error(self, exc: FirmwareError) -> None:
        text = str(exc)
        self.get_logger().warn(text)
        self._error_pub.publish(String(data=text))

    # ------------------------------------------------------------ komendy
    def _on_move_to(self, target: Point) -> None:
        cmd = ""
        try:
            cmd = format_move(target.x * 1000.0, target.y * 1000.0, target.z * 1000.0,
                              elbow_up=self._elbow_up,
                              phi_deg=self._current_phi() if self._keep_orientation else None)
            reply = self._client.command(cmd)
            self.get_logger().info(f"{cmd} -> {reply}")
        except FirmwareError as exc:
            self._report_error(exc)

    def _current_phi(self) -> float:
        """Orientacja do utrzymania; ta sama, dopoki nikt nie obroci narzedzia."""
        st = self._client.status()
        phi = st.j1_deg + st.j2_deg + st.tool_deg
        if (self._held_phi is None
                or abs(math.remainder(phi - self._held_phi, 360.0)) > 0.1):
            self._held_phi = phi
        return self._held_phi

    def _on_jaw(self, msg: Float64) -> None:
        try:
            self._client.command(f"JAW {msg.data * 1000.0:.2f}")
        except FirmwareError as exc:
            self._report_error(exc)

    def _run(self, cmd: str, response, timeout: float = 2.0, urgent: bool = False):
        try:
            send = self._client.urgent if urgent else self._client.command
            reply = send(cmd, timeout=timeout)
            response.success = True
            response.message = reply or "OK"
        except FirmwareError as exc:
            self._report_error(exc)
            response.success = False
            response.message = str(exc)
        return response

    def _on_home(self, _request, response):
        # Homing w firmware jest blokujacy: na sprzecie moze trwac do kilku minut.
        return self._run("HOME", response, timeout=600.0)

    def _on_set_home(self, _request, response):
        return self._run("SETHOME", response)

    def _on_grip(self, request, response):
        return self._run(f"GRIP {1 if request.data else 0}", response)

    def _on_stop(self, _request, response):
        return self._run("STOP", response, timeout=5.0, urgent=True)

    def _on_estop(self, _request, response):
        return self._run("ESTOP", response, timeout=5.0, urgent=True)

    def _on_enable(self, _request, response):
        return self._run("ENABLE", response)


def main(args=None) -> None:
    rclpy.init(args=args)
    node = ScaraDriver()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
