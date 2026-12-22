/* Widok 3D robota (Three.js z vendor/, siatki z cad/v3/glb przez backend).

   Klatka powstaje tylko wtedy, gdy cos sie zmienia: ruch robota, kamera, punkty
   albo rozmiar okna. Robot w bezruchu = zero klatek. */

import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { createRig } from "./robot_rig.mjs";

const TRAIL_MAX = 2000;          // punktow sladu
const TRAIL_STEP_M = 0.0005;     // nowy punkt sladu co 0.5 mm
const FLOOR_Z = -0.02;           // spod ramy (cad/v3/model.json)
const AXES = ["j1", "j2", "z", "tool"];
const ZERO = { j1: 0, j2: 0, z: 0, tool: 0 };

/* container - element, w ktorym powstaje <canvas>;
   onLost - wolane, gdy przegladarka odbierze WebGL.
   Rzuca wyjatek, gdy WebGL nie dziala albo siatek nie da sie wczytac. */
export async function createView3D(container, geometry, onLost) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  try {
    return await build(renderer, container, geometry, onLost);
  } catch (e) {
    renderer.dispose();
    renderer.forceContextLoss();
    throw e;
  }
}

async function build(renderer, container, geometry, onLost) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x26323e);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x5a6673, 2.2));
  for (const [x, y, z, power] of [[0.6, 1.2, 0.8, 2.2], [-0.8, 0.6, -0.6, 0.9]]) {
    const light = new THREE.DirectionalLight(0xffffff, power);
    light.position.set(x, y, z);
    scene.add(light);
  }

  const rig = createRig(THREE, geometry);
  scene.add(rig.root);
  const grid = new THREE.GridHelper(1, 20, 0x52677c, 0x3a4a5a);  // oczko 50 mm
  grid.position.y = FLOOR_Z;
  scene.add(grid);

  // ------------------------------------------------------------- siatki
  const loader = new GLTFLoader();
  const materials = new Set();
  // Kolory w GLB z cad/v3 sa zapisane jako RGB/255 (sRGB), a glTF kaze je czytac
  // jako liniowe - bez przeliczenia model jest wyprany wzgledem podglad.png.
  const loadParts = parts => Promise.all(Object.entries(parts).map(async ([name, group]) => {
    const gltf = await loader.loadAsync(`/api/model3d/${name}.glb`);
    gltf.scene.traverse(o => {
      if (!o.isMesh || materials.has(o.material)) return;
      materials.add(o.material);
      o.material.color.convertSRGBToLinear();
    });
    group.add(gltf.scene);
  }));
  await loadParts(rig.parts);

  // ------------------------------------------------ koncowka, slad, punkty
  const tipMaterial = new THREE.MeshBasicMaterial({ color: 0x34d17b });
  rig.tip.add(new THREE.Mesh(new THREE.SphereGeometry(0.006, 20, 14), tipMaterial));

  const trailData = new THREE.BufferAttribute(new Float32Array(TRAIL_MAX * 3), 3);
  trailData.setUsage(THREE.DynamicDrawUsage);
  const trailGeometry = new THREE.BufferGeometry().setAttribute("position", trailData);
  trailGeometry.setDrawRange(0, 0);
  const trail = new THREE.Line(trailGeometry, new THREE.LineBasicMaterial({ color: 0x38b6ff }));
  trail.frustumCulled = false;  // slad rosnie, a jego obrys nie jest przeliczany
  rig.root.add(trail);
  let trailCount = 0;

  function addTrailPoint(p) {
    const a = trailData.array;
    if (trailCount > 0) {
      const i = (trailCount - 1) * 3;
      if (Math.hypot(p.x - a[i], p.y - a[i + 1], p.z - a[i + 2]) < TRAIL_STEP_M) return;
    }
    if (trailCount === TRAIL_MAX) {  // zapomnij najstarsza cwiartke
      const cut = TRAIL_MAX / 4;
      a.copyWithin(0, cut * 3);
      trailCount -= cut;
    }
    p.toArray(a, trailCount * 3);
    trailCount += 1;
    trailGeometry.setDrawRange(0, trailCount);
    trailData.needsUpdate = true;
  }

  const markers = new THREE.Group();
  rig.root.add(markers);
  const markerGeometry = new THREE.SphereGeometry(0.005, 16, 12);
  const markerMaterial = new THREE.MeshBasicMaterial({ color: 0xffb347 });
  let pointsKey = "";

  function label(text) {
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    const font = "600 28px 'Segoe UI', system-ui, sans-serif";
    ctx.font = font;
    canvas.width = Math.ceil(ctx.measureText(text).width) + 12;
    canvas.height = 40;
    ctx.font = font;
    ctx.lineWidth = 6;
    ctx.strokeStyle = "#0a0e12";
    ctx.fillStyle = "#ffd9a0";
    ctx.textBaseline = "middle";
    ctx.strokeText(text, 6, 20);
    ctx.fillText(text, 6, 20);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial(
      { map: texture, depthTest: false, sizeAttenuation: false }));
    sprite.scale.set(0.03 * canvas.width / canvas.height, 0.03, 1);
    sprite.center.set(-0.05, -0.3);
    return sprite;
  }

  function setPoints(points) {
    const tipZ = rig.tip.position.z;
    const key = JSON.stringify([tipZ, points.map(p => [p.name, p.x, p.y, p.z])]);
    if (key === pointsKey) return;
    pointsKey = key;
    markers.traverse(o => { if (o.isSprite) { o.material.map.dispose(); o.material.dispose(); } });
    markers.clear();
    for (const p of points) {
      const dot = new THREE.Mesh(markerGeometry, markerMaterial);
      dot.position.set(p.x / 1000, p.y / 1000, p.z / 1000 + tipZ);
      dot.add(label(p.name));
      markers.add(dot);
    }
    requestRender();
  }

  // ------------------------------------------------------------- kamera
  const camera = new THREE.PerspectiveCamera(38, 1, 0.02, 10);
  container.prepend(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.15;
  controls.minDistance = 0.15;
  controls.maxDistance = 4;

  function resetCamera() {
    controls.target.set(0.02, 0.25, 0);
    // Waski panel: odsun kamere, zeby zmiescic caly zasieg na szerokosc.
    const k = Math.max(1, 1.35 / camera.aspect);
    camera.position.set(0.02 + 0.62 * k, 0.25 + 0.42 * k, 0.88 * k);
    controls.update();
    requestRender();
  }

  // ---------------------------------------------------- ruch i klatki
  let shown = { ...ZERO };          // co jest narysowane
  let from = shown, to = shown;     // odcinek miedzy dwoma odczytami
  let segmentStart = 0, segmentMs = 100, lastChange = 0;
  let certain = null;
  let active = false, scheduled = false, disposed = false;
  let frames = 0;
  const tipPosition = new THREE.Vector3();

  function requestRender() {
    if (scheduled || !active || disposed) return;
    scheduled = true;
    requestAnimationFrame(frame);
  }

  function frame(now) {
    scheduled = false;
    if (!active || disposed) return;
    const k = Math.min(1, Math.max(0, (now - segmentStart) / segmentMs));
    if (shown !== to) {
      shown = k >= 1 ? to
        : Object.fromEntries(AXES.map(a => [a, from[a] + (to[a] - from[a]) * k]));
      rig.setPose(shown);
    }
    const cameraMoves = controls.update();
    renderer.render(scene, camera);
    frames += 1;
    if (shown !== to || cameraMoves) requestRender();
  }

  let mounted = false, jaw = null, gripperLoaded = false;

  /* Chwytak widac, gdy firmware zglasza GRIPPER=1; siatki wczytuja sie raz. */
  function setGripper(status) {
    const next = Boolean(status && status.tool_mounted);
    if (next !== mounted) {
      mounted = next;
      rig.setGripper(mounted);
      clearTrail();  // koncowka jest teraz na innej wysokosci
    }
    if (mounted && !gripperLoaded) {
      gripperLoaded = true;
      loadParts(rig.gripper).then(() => {
        paintCertainty();
        requestRender();
      }).catch(e => { gripperLoaded = false; console.error(e); });
    }
    if (mounted && status.jaw != null && status.jaw !== jaw) {
      jaw = status.jaw;
      rig.setJaw(jaw);
      requestRender();
    }
  }

  function setCertain(value) {
    if (value === certain) return;
    certain = value;
    paintCertainty();
    requestRender();
  }

  function paintCertainty() {
    for (const m of materials) {
      m.transparent = !certain;
      m.opacity = certain ? 1 : 0.35;
      m.needsUpdate = true;
    }
  }

  /* status - ten sam obiekt, z ktorego korzysta widok 2D. */
  function update(status, points) {
    setGripper(status);
    setPoints(points || []);
    const known = status && status.j1 !== undefined;
    setCertain(Boolean(known && status.homed));
    const next = known ? Object.fromEntries(AXES.map(a => [a, status[a]])) : { ...ZERO };
    const color = known && status.grip ? 0xff5b5b : 0x34d17b;
    if (tipMaterial.color.getHex() !== color) {
      tipMaterial.color.setHex(color);
      requestRender();
    }
    if (AXES.every(a => next[a] === to[a])) return;

    // Kolejny odcinek trwa tyle, ile minelo od poprzedniej zmiany, wiec ruch jest
    // ciagly; obraz jest o jeden odczyt (ok. 0.1 s) za robotem.
    const now = performance.now();
    segmentMs = Math.min(250, Math.max(50, now - lastChange));
    segmentStart = lastChange = now;
    from = shown;
    to = next;
    if (certain) {
      // Slad z odczytow, nie z wygladzania: polozenia, ktore robot zglosil.
      rig.setPose(to);
      rig.root.updateMatrixWorld(true);
      addTrailPoint(rig.root.worldToLocal(rig.tip.getWorldPosition(tipPosition)));
      rig.setPose(shown);
    }
    requestRender();
  }

  function clearTrail() {
    trailCount = 0;
    trailGeometry.setDrawRange(0, 0);
    requestRender();
  }

  function resize() {
    const { clientWidth: w, clientHeight: h } = container;
    if (!w || !h) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    requestRender();
  }

  const observer = new ResizeObserver(resize);
  controls.addEventListener("change", requestRender);
  renderer.domElement.addEventListener("webglcontextlost", () => {
    if (!disposed) { dispose(); onLost(); }
  });

  function dispose() {
    disposed = true;
    observer.disconnect();
    controls.dispose();
    renderer.domElement.remove();
    renderer.dispose();
  }

  let firstShow = true;
  function setActive(value) {
    active = value;
    if (!active) return;
    resize();
    if (firstShow) { firstShow = false; resetCamera(); }
    requestRender();
  }

  observer.observe(container);
  return {
    update, clearTrail, resetCamera, setActive, dispose,
    stats: () => ({ frames, trail: trailCount, triangles: renderer.info.render.triangles }),
  };
}
