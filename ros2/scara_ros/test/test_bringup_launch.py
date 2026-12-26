"""bringup.launch.py z chwytakiem: robot_state_publisher przyjmuje URDF i liczy tool_tip."""

import time
import unittest

import launch
import launch_testing.actions
import rclpy
from ament_index_python.packages import get_package_share_directory
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from rclpy.qos import DurabilityPolicy, QoSProfile
from tf2_msgs.msg import TFMessage


def generate_test_description():
    share = get_package_share_directory("scara_ros")
    bringup = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(f"{share}/launch/bringup.launch.py"),
        launch_arguments={"gripper": "true", "keep_orientation": "true"}.items())
    return launch.LaunchDescription([bringup, launch_testing.actions.ReadyToTest()]), {}


class TestBringup(unittest.TestCase):
    def test_gripper_model_published(self):
        rclpy.init()
        node = rclpy.create_node("bringup_test")
        frames = {}

        def on_tf(msg):
            for t in msg.transforms:
                frames[t.child_frame_id] = t.transform.translation

        static = QoSProfile(depth=10, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        node.create_subscription(TFMessage, "/tf_static", on_tf, static)
        node.create_subscription(TFMessage, "/tf", on_tf, 10)
        try:
            end = time.monotonic() + 20
            while time.monotonic() < end and not {"tool_tip", "gripper", "link2"} <= set(frames):
                rclpy.spin_once(node, timeout_sec=0.1)
            self.assertAlmostEqual(frames["tool_tip"].z, 0.09235, places=5)
            self.assertAlmostEqual(frames["link2"].x, 0.13993, places=5)
        finally:
            node.destroy_node()
            rclpy.shutdown()
