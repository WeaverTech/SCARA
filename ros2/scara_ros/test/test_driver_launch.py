"""Test integracyjny ROS 2: driver na symulatorze, joint_states, home, move_to.

Uruchamiany przez `colcon test` (launch_testing). Wymaga zbudowanego pakietu.
"""

import math
import time
import unittest

import launch
import launch_ros.actions
import launch_testing.actions
import pytest
import rclpy
from geometry_msgs.msg import Point
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64, String
from std_srvs.srv import SetBool, Trigger

L1_MM, L2_MM = 139.93, 140.0  # YAML: ramie.L1_mm, ramie.L2_mm


@pytest.mark.launch_test
def generate_test_description():
    driver = launch_ros.actions.Node(
        package="scara_ros", executable="scara_driver", name="scara_driver",
        parameters=[{"port": "sim", "rate_hz": 20.0}], output="screen")
    return launch.LaunchDescription([driver, launch_testing.actions.ReadyToTest()]), {}


class TestScaraDriver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()

    @classmethod
    def tearDownClass(cls):
        rclpy.shutdown()

    def setUp(self):
        self.node = rclpy.create_node("scara_driver_test")
        self.joints = None
        self.node.create_subscription(JointState, "/joint_states", self._on_joints, 10)

    def tearDown(self):
        self.node.destroy_node()

    def _on_joints(self, msg):
        self.joints = dict(zip(msg.name, msg.position))

    def _spin_until(self, predicate, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=0.05)
            if predicate():
                return True
        return False

    def _call(self, srv_type, name, request):
        client = self.node.create_client(srv_type, name)
        self.assertTrue(client.wait_for_service(timeout_sec=10.0), name)
        future = client.call_async(request)
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=10.0)
        return future.result()

    def test_home_then_move(self):
        self.assertTrue(self._spin_until(lambda: self.joints is not None, 15.0),
                        "brak /joint_states")
        self.assertEqual(set(self.joints), {"z_lift", "shoulder", "elbow", "tool"})

        res = self._call(Trigger, "/scara_driver/home", Trigger.Request())
        self.assertTrue(res.success, res.message)

        res = self._call(SetBool, "/scara_driver/grip", SetBool.Request(data=True))
        self.assertTrue(res.success, res.message)

        jaw = self.node.create_publisher(Float64, "/scara_driver/jaw", 10)
        self.assertTrue(self._spin_until(lambda: jaw.get_subscription_count() > 0, 10.0))
        errors = []
        self.node.create_subscription(String, "/scara_driver/last_error",
                                      lambda msg: errors.append(msg.data), 10)
        self._spin_until(lambda: False, 1.0)      # polaczenie subskrypcji
        jaw.publish(Float64(data=0.02))
        jaw.publish(Float64(data=0.05))           # poza zakresem -> last_error
        self.assertTrue(self._spin_until(lambda: errors, 5.0))
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("JOINT_LIMIT", errors[0])

        pub = self.node.create_publisher(Point, "/scara_driver/move_to", 10)
        target = Point(x=0.15, y=0.05, z=0.01)
        time.sleep(0.5)
        pub.publish(target)

        def reached():
            if self.joints is None:
                return False
            t1, t2 = self.joints["shoulder"], self.joints["elbow"]
            x = L1_MM * math.cos(t1) + L2_MM * math.cos(t1 + t2)
            y = L1_MM * math.sin(t1) + L2_MM * math.sin(t1 + t2)
            return (abs(x - 150.0) < 0.5 and abs(y - 50.0) < 0.5
                    and abs(self.joints["z_lift"] - 0.01) < 1e-3)

        self.assertTrue(self._spin_until(reached, 40.0),
                        f"robot nie dojechal do celu, stawy: {self.joints}")

        # E-STOP kasuje homing i odlacza sterowniki; ENABLE je zalacza.
        for name in ("stop", "estop", "enable"):
            res = self._call(Trigger, f"/scara_driver/{name}", Trigger.Request())
            self.assertTrue(res.success, res.message)
        states = []
        self.node.create_subscription(String, "/scara_driver/state",
                                      lambda msg: states.append(msg.data), 10)
        self.assertTrue(self._spin_until(lambda: "NOT_HOMED" in states, 5.0))

    def test_stop_during_home(self):
        """~/stop musi przejsc, gdy ~/home blokuje swoja grupe callbackow."""
        self.assertTrue(self._spin_until(lambda: self.joints is not None, 15.0))
        self._call(Trigger, "/scara_driver/enable", Trigger.Request())
        home = self.node.create_client(Trigger, "/scara_driver/home")
        self.assertTrue(home.wait_for_service(timeout_sec=10.0))
        self._call(Trigger, "/scara_driver/stop", Trigger.Request())  # polaczenie serwisu
        future = home.call_async(Trigger.Request())
        self._spin_until(lambda: False, 0.05)
        res = self._call(Trigger, "/scara_driver/stop", Trigger.Request())
        self.assertTrue(res.success, res.message)
        self.assertTrue(self._spin_until(future.done, 5.0), "home nie wrocil")
