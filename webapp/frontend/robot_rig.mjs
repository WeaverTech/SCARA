/* Skladanie robota z 5 czesci wedlug cad/v3/README.md:

     rama   = I
     wozek  = T(0, 0, Z)
     czlon1 = wozek  * Rz(J1)
     czlon2 = czlon1 * T(L1, 0, 0) * Rz(J2)
     j3     = czlon2 * T(L2, 0, 0) * Rz(J3)

   Metry, os pionowa Z, katy w konwencji firmware. Bez DOM i WebGL, bo ten sam
   plik uruchamia test (tests/test_view3d.py) w Node. */

const RAD = Math.PI / 180;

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

  // Koncowka: spod kola J3, tu bedzie mocowany chwytak.
  const tip = new THREE.Group();
  tip.position.z = g.tip_z / 1000;
  parts.j3.add(tip);

  /* status: j1, j2, tool [st.], z [mm] - jak w STATUS. */
  function setPose(status) {
    parts.wozek.position.z = status.z / 1000;
    parts.czlon1.rotation.z = status.j1 * RAD;
    parts.czlon2.rotation.z = status.j2 * RAD;
    parts.j3.rotation.z = status.tool * RAD;
  }

  return { root, parts, tip, setPose };
}
