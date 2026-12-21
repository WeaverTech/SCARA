"""Sterownik SCARA + robot_state_publisher (+ opcjonalnie rosbag i RViz).

    ros2 launch scara_ros bringup.launch.py                      # symulator protokolu
    ros2 launch scara_ros bringup.launch.py port:=/dev/ttyACM0   # prawdziwy robot
    ros2 launch scara_ros bringup.launch.py record:=true         # + nagranie rosbaga (MCAP)
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory("scara_ros")
    with open(os.path.join(share, "urdf", "scara.urdf"), encoding="utf-8") as f:
        robot_description = f.read()

    port = LaunchConfiguration("port")
    return LaunchDescription([
        DeclareLaunchArgument("port", default_value="sim",
                              description="port szeregowy albo 'sim'"),
        DeclareLaunchArgument("record", default_value="false",
                              description="nagraj /joint_states i stan do rosbaga"),
        DeclareLaunchArgument("bag_dir", default_value="scara_bag",
                              description="katalog wyjsciowy rosbaga"),
        DeclareLaunchArgument("rviz", default_value="false"),
        Node(package="scara_ros", executable="scara_driver", name="scara_driver",
             parameters=[{"port": port}], output="screen"),
        Node(package="robot_state_publisher", executable="robot_state_publisher",
             parameters=[{"robot_description": robot_description}]),
        ExecuteProcess(
            cmd=["ros2", "bag", "record", "-s", "mcap", "-o", LaunchConfiguration("bag_dir"),
                 "/joint_states", "/tf", "/scara_driver/state", "/scara_driver/move_to",
                 "/scara_driver/last_error"],
            condition=IfCondition(LaunchConfiguration("record")), output="screen"),
        Node(package="rviz2", executable="rviz2",
             condition=IfCondition(LaunchConfiguration("rviz"))),
    ])
