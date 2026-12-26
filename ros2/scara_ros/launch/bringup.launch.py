"""Sterownik SCARA + robot_state_publisher (+ opcjonalnie rosbag i RViz).

    ros2 launch scara_ros bringup.launch.py                      # symulator protokolu
    ros2 launch scara_ros bringup.launch.py port:=/dev/ttyACM0   # prawdziwy robot
    ros2 launch scara_ros bringup.launch.py gripper:=true        # model z chwytakiem
    ros2 launch scara_ros bringup.launch.py record:=true         # + nagranie rosbaga (MCAP)
"""

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import (Command, LaunchConfiguration, PathJoinSubstitution,
                                  PythonExpression)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    share = get_package_share_directory("scara_ros")
    urdf = PythonExpression(["'scara_chwytak.urdf' if '", LaunchConfiguration("gripper"),
                             "'.lower() == 'true' else 'scara.urdf'"])
    robot_description = ParameterValue(
        Command(["cat ", PathJoinSubstitution([share, "urdf", urdf])]), value_type=str)

    port = LaunchConfiguration("port")
    return LaunchDescription([
        DeclareLaunchArgument("port", default_value="sim",
                              description="port szeregowy albo 'sim'"),
        DeclareLaunchArgument("record", default_value="false",
                              description="nagraj /joint_states i stan do rosbaga"),
        DeclareLaunchArgument("bag_dir", default_value="scara_bag",
                              description="katalog wyjsciowy rosbaga"),
        DeclareLaunchArgument("rviz", default_value="false"),
        DeclareLaunchArgument("gripper", default_value="false",
                              description="URDF z chwytakiem; firmware: GRIPPER_MOUNTED 1"),
        DeclareLaunchArgument("keep_orientation", default_value="false",
                              description="~/move_to nie obraca narzedzia z ramieniem"),
        Node(package="scara_ros", executable="scara_driver", name="scara_driver",
             parameters=[{"port": port,
                          "keep_orientation": ParameterValue(
                              LaunchConfiguration("keep_orientation"), value_type=bool)}], output="screen"),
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
