/* Skladanie robota z 5 czesci wedlug cad/v3/README.md:

     rama   = I
     wozek  = T(0, 0, Z)
     czlon1 = wozek  * Rz(J1)
     czlon2 = czlon1 * T(L1, 0, 0) * Rz(J2)
     j3     = czlon2 * T(L2, 0, 0) * Rz(J3)

   Metry, os pionowa Z, katy w konwencji firmware. Bez DOM i WebGL, bo ten sam
   plik uruchamia test (tests/test_view3d.py) w Node. */

const RAD = Math.PI / 180;

/* Chwytak wedlug cad/v3/README.md:

     korpus    = j3 * T(0, 0, kolnierz) * Rz(90 st.)
     szczeka_a = korpus * T(+X, 0, 0)
     szczeka_b = korpus * T(-X, 0, 0)     rozstaw = 2 * X */

/* THREE - modul three.js, g - odpowiedz /api/geometry (mm). */
export function createRig(THREE, g) {
  const root = new THREE.Group();
  root.rotation.x = -Math.PI / 2;  // Z w gore -> Y w gore (three.js)

  const parts = {};
  for (const name of ["rama", "wozek", "czlon1", "czlon2", "j3"]) {
    parts[name] = new THREE.Group();
    parts[name].name = name;
  }
  root.add(parts.rama, parts.wozek);
  parts.wozek.add(parts.czlon1);
  parts.czlon1.add(parts.czlon2);
  parts.czlon2.add(parts.j3);
  parts.czlon2.position.x = g.l1 / 1000;
  parts.j3.position.x = g.l2 / 1000;

  const tip = new THREE.Group();
  tip.position.z = g.tip_z / 1000;
  parts.j3.add(tip);

  const gripper = {};
  for (const name of ["chwytak_korpus", "chwytak_szczeka_a", "chwytak_szczeka_b"]) {
    gripper[name] = new THREE.Group();
    gripper[name].name = name;
  }
  gripper.chwytak_korpus.position.z = g.tip_z / 1000;
  gripper.chwytak_korpus.rotation.z = Math.PI / 2;
  gripper.chwytak_korpus.add(gripper.chwytak_szczeka_a, gripper.chwytak_szczeka_b);
  gripper.chwytak_korpus.visible = false;
  parts.j3.add(gripper.chwytak_korpus);

  /* Koncowka: z chwytakiem koniec palcow, bez niego kolnierz. */
  function setGripper(mounted) {
    gripper.chwytak_korpus.visible = mounted;
    tip.position.z = (mounted ? g.tool_tip_z : g.tip_z) / 1000;
  }

  function setJaw(spreadMm) {
    gripper.chwytak_szczeka_a.position.x = spreadMm / 2000;
    gripper.chwytak_szczeka_b.position.x = -spreadMm / 2000;
  }

  /* status: j1, j2, tool [st.], z [mm] - jak w STATUS. */
  function setPose(status) {
    parts.wozek.position.z = status.z / 1000;
    parts.czlon1.rotation.z = status.j1 * RAD;
    parts.czlon2.rotation.z = status.j2 * RAD;
    parts.j3.rotation.z = status.tool * RAD;
  }

  return { root, parts, gripper, tip, setPose, setGripper, setJaw };
}
