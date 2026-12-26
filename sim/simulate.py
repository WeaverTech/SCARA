"""Symulacja robota SCARA w PyBullet z wykorzystaniem modelu URDF.

Tryby:
  python simulate.py            # okno GUI (wymaga srodowiska graficznego)
  python simulate.py --headless # bez okna (walidacja URDF + FK), do CI/serwera
  python simulate.py --demo     # przejazd po przykladowej trajektorii
  python simulate.py --gripper  # model z chwytakiem (scara_chwytak.urdf)

Mapowanie stawow URDF:
  z_lift (prismatic), shoulder, elbow, tool (revolute)
"""

from __future__ import annotations

import argparse
import math
import os
import time

import pybullet as p
import pybullet_data

from kinematics import GEOMETRY, JointState, Pose, ScaraKinematics

URDF_DIR = os.path.dirname(os.path.abspath(__file__))
MASSLESS_LINKS = ("tool_tip", "table")
JOINT_NAMES = ["z_lift", "shoulder", "elbow", "tool"]


def connect(headless: bool) -> int:
    mode = p.DIRECT if headless else p.GUI
    cid = p.connect(mode)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -9.81)
    return cid


def load_robot(gripper: bool = False) -> tuple[int, dict]:
    name = "scara_chwytak.urdf" if gripper else "scara.urdf"
    robot = p.loadURDF(os.path.join(URDF_DIR, name), useFixedBase=True)
    print(f"Zaladowano URDF: {name}")
    joint_index = {}
    for j in range(p.getNumJoints(robot)):
        info = p.getJointInfo(robot, j)
        name = info[1].decode("utf-8")
        joint_index[name] = j
        # Czlony bez masy (tool_tip, table) to tylko uklady odniesienia, a PyBullet
        # daje im domyslnie 1 kg - na koncu ramienia zafalszowaloby to dynamike.
        if info[12].decode("utf-8") in MASSLESS_LINKS:
            p.changeDynamics(robot, j, mass=1e-6, localInertiaDiagonal=[1e-9] * 3)
    mass = sum(p.getDynamicsInfo(robot, j)[0] for j in range(p.getNumJoints(robot)))
    print(f"Masa czlonow: {mass:.3f} kg")
    return robot, joint_index


def apply_joint_state(robot: int, joint_index: dict, q: JointState) -> None:
    targets = {
        "z_lift": q.z,
        "shoulder": q.theta1,
        "elbow": q.theta2,
        "tool": q.theta_tool,
    }
    for name, value in targets.items():
        p.setJointMotorControl2(
            robot, joint_index[name], p.POSITION_CONTROL,
            targetPosition=value, force=50.0,
        )


def tcp_world_position(robot: int) -> tuple[float, float, float]:
    tip = None
    for j in range(p.getNumJoints(robot)):
        if p.getJointInfo(robot, j)[12].decode("utf-8") == "tool_tip":
            tip = j
            break
    if tip is None:
        return (0.0, 0.0, 0.0)
    state = p.getLinkState(robot, tip, computeForwardKinematics=True)
    return state[0]


def run_demo(robot: int, joint_index: dict, kin: ScaraKinematics,
             headless: bool) -> None:
    """Przejazd po prostokatnej trajektorii w plaszczyznie XY z IK."""
    waypoints = [
        Pose(x=0.20, y=0.05, z=0.10, phi=0.0),
        Pose(x=0.20, y=-0.05, z=0.10, phi=0.0),
        Pose(x=0.16, y=-0.05, z=0.15, phi=0.0),
        Pose(x=0.16, y=0.05, z=0.15, phi=0.0),
    ]
    prev = None
    for wp in waypoints:
        q = kin.inverse(wp, elbow="up")
        if q is None or not kin.within_limits(q):
            print(f"  [SKIP] punkt poza zasiegiem albo limitami stawow: {wp}")
            continue
        if prev is not None and kin.path_hits_collision_zone(prev, q):
            print(f"  [SKIP] kolizja z rama na trasie: {wp}")
            continue
        prev = q
        apply_joint_state(robot, joint_index, q)
        for _ in range(240):
            p.stepSimulation()
            if not headless:
                time.sleep(1.0 / 240.0)
        steps = kin.joint_to_steps(q)
        print(f"  TCP cel=({wp.x:.3f},{wp.y:.3f},{wp.z:.3f}) "
              f"kroki={steps}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Symulacja SCARA (PyBullet)")
    parser.add_argument("--headless", action="store_true",
                        help="tryb bez okna (DIRECT)")
    parser.add_argument("--demo", action="store_true",
                        help="przejazd po przykladowej trajektorii")
    parser.add_argument("--gripper", action="store_true",
                        help="model z zalozonym chwytakiem")
    args = parser.parse_args()

    kin = ScaraKinematics(tool=args.gripper)
    connect(headless=args.headless)
    robot, joint_index = load_robot(args.gripper)

    print(f"Liczba stawow: {p.getNumJoints(robot)}")
    for name in JOINT_NAMES:
        assert name in joint_index, f"Brak stawu '{name}' w URDF!"
    print("Stawy sterowane:", JOINT_NAMES)

    # Weryfikacja FK URDF vs analityczna kinematyka.
    q = JointState(z=0.10, theta1=math.radians(30), theta2=math.radians(40))
    apply_joint_state(robot, joint_index, q)
    for _ in range(480):
        p.stepSimulation()
    pose = kin.forward(q)
    tcp = tcp_world_position(robot)
    # Pozycja analityczna jest wzgledem osi J1 i pozycji 0 osi Z.
    tip_z = (GEOMETRY.tool_tcp_z_mm if args.gripper else GEOMETRY.tip_z_mm) / 1000.0
    error = math.dist(tcp, (kin.z_offset + pose.x, pose.y, tip_z + pose.z))
    print(f"FK analityczna (uklad barku): x={pose.x:.4f} y={pose.y:.4f}")
    print(f"TCP w swiecie (PyBullet):     x={tcp[0]:.4f} y={tcp[1]:.4f} "
          f"z={tcp[2]:.4f}")
    print(f"Blad polozenia koncowki: {error * 1000:.2f} mm")

    if args.demo:
        print("=== DEMO: trajektoria z IK ===")
        run_demo(robot, joint_index, kin, headless=args.headless)

    if not args.headless:
        print("Okno GUI aktywne. Zamknij okno, aby zakonczyc.")
        try:
            while p.isConnected():
                p.stepSimulation()
                time.sleep(1.0 / 240.0)
        except KeyboardInterrupt:
            pass

    p.disconnect()


if __name__ == "__main__":
    main()
