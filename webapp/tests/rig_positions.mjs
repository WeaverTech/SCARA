// Uruchamiane przez test_view3d.py: na wejsciu {geometry, poses}, na wyjsciu
// polozenie osi J3, koncowki i kierunek J3 [m] w ukladzie robota (Z w gore).
import * as THREE from "../frontend/vendor/three/build/three.module.min.js";
import { createRig } from "../frontend/robot_rig.mjs";

let text = "";
for await (const chunk of process.stdin) text += chunk;
const { geometry, poses } = JSON.parse(text);
const rig = createRig(THREE, geometry);
const v = new THREE.Vector3();
console.log(JSON.stringify(poses.map(pose => {
  rig.setPose(pose);
  rig.setGripper(Boolean(pose.gripper));
  rig.setJaw(pose.jaw || 0);
  rig.root.updateMatrixWorld(true);
  const local = p => rig.root.worldToLocal(p).toArray();
  const j3 = local(rig.parts.j3.getWorldPosition(v));
  const world = rig.parts.j3.getWorldPosition(new THREE.Vector3()).toArray();
  const ahead = local(v.set(1, 0, 0).applyMatrix4(rig.parts.j3.matrixWorld));
  return {
    j3, world,
    tip: local(rig.tip.getWorldPosition(v)),
    elbow: local(rig.parts.czlon2.getWorldPosition(v)),
    body: local(rig.gripper.chwytak_korpus.getWorldPosition(v)),
    jawA: local(rig.gripper.chwytak_szczeka_a.getWorldPosition(v)),
    jawB: local(rig.gripper.chwytak_szczeka_b.getWorldPosition(v)),
    dir: [ahead[0] - j3[0], ahead[1] - j3[1]],
  };
})));
