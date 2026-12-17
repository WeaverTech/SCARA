"""Demo: homing, potem kwadrat w plaszczyznie XY przez ~/move_to.

Przydatne do nagrania rosbaga z tym samym ruchem w symulatorze i na robocie:
    ros2 launch scara_ros bringup.launch.py port:=sim record:=true
    ros2 run scara_ros demo_square

Parametry: side (m, 0.06), center_x (m, 0.18), center_y (m, 0.0), z (m, 0.03), dwell_s (s, 4.0)
"""

from __future__ import annotations

import time

import rclpy
from geometry_msgs.msg import Point
from rclpy.node import Node
from std_msgs.msg import String
from std_srvs.srv import Trigger


class DemoSquare(Node):
    def __init__(self) -> None:
        super().__init__("demo_square")
        self.side = self.declare_parameter("side", 0.06).value
        self.cx = self.declare_parameter("center_x", 0.18).value
        self.cy = self.declare_parameter("center_y", 0.0).value
        self.z = self.declare_parameter("z", 0.03).value
        self.dwell = self.declare_parameter("dwell_s", 4.0).value
        self.state = ""
        self.pub = self.create_publisher(Point, "/scara_driver/move_to", 10)
        self.create_subscription(String, "/scara_driver/state", self._on_state, 10)
        self.home = self.create_client(Trigger, "/scara_driver/home")

    def _on_state(self, msg: String) -> None:
        self.state = msg.data

    def corners(self):
        h = self.side / 2.0
        return [(self.cx - h, self.cy - h), (self.cx + h, self.cy - h),
                (self.cx + h, self.cy + h), (self.cx - h, self.cy + h),
                (self.cx - h, self.cy - h)]

    def wait_idle(self, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        seen_moving = False
        while time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.05)
            seen_moving |= self.state == "MOVING"
            if seen_moving and self.state == "IDLE":
                return True
        return False

    def run(self) -> None:
        if not self.home.wait_for_service(timeout_sec=10.0):
            raise RuntimeError("brak serwisu /scara_driver/home")
        future = self.home.call_async(Trigger.Request())
        rclpy.spin_until_future_complete(self, future, timeout_sec=200.0)
        self.get_logger().info(f"home: {future.result().message}")
        for x, y in self.corners():
            self.pub.publish(Point(x=x, y=y, z=self.z))
            self.get_logger().info(f"move_to x={x:.3f} y={y:.3f} z={self.z:.3f}")
            if not self.wait_idle(self.dwell + 30.0):
                self.get_logger().warn("ruch nie zakonczyl sie w czasie")


def main(args=None) -> None:
    rclpy.init(args=args)
    node = DemoSquare()
    try:
        node.run()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
