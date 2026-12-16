// 3D body scene (spec 17.4, 17.5). A procedural placeholder built from the anatomy capsule
// geometry on a humanoid rig with standard bone names, so a rigged glTF can later replace it.
// Everything animates from the PresentationFrame only (no physiology here). Skin uses a custom
// shader (onBeforeCompile) with per-region uniforms for pallor/cyanosis/mottling/flush/sweat;
// x-ray reveals bones, vessels (red/blue), nerves (yellow), organs and brain regions, plus
// hematoma/pleural volumes. Wounds, blood (arterial spurt particles synced to cardiac phase, a
// growing ground pool) and devices are attached to the rig.

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const Y = new THREE.Vector3(0, 1, 0);

// rig parent chain + where each bone's joint sits on its hull segment ("top" = max-Y end for
// limbs, "bottom" = min-Y base for the torso so flexion pivots naturally).
const RIG = {
  hips: { parent: null, pivot: "center" },
  spine: { parent: "hips", pivot: "bottom" },
  chest: { parent: "spine", pivot: "bottom" },
  neck: { parent: "chest", pivot: "bottom" },
  head: { parent: "neck", pivot: "bottom" },
  upper_arm_L: { parent: "chest", pivot: "top" }, forearm_L: { parent: "upper_arm_L", pivot: "top" }, hand_L: { parent: "forearm_L", pivot: "top" },
  upper_arm_R: { parent: "chest", pivot: "top" }, forearm_R: { parent: "upper_arm_R", pivot: "top" }, hand_R: { parent: "forearm_R", pivot: "top" },
  thigh_L: { parent: "hips", pivot: "top" }, shin_L: { parent: "thigh_L", pivot: "top" }, foot_L: { parent: "shin_L", pivot: "top" },
  thigh_R: { parent: "hips", pivot: "top" }, shin_R: { parent: "thigh_R", pivot: "top" }, foot_R: { parent: "shin_R", pivot: "top" },
};

// hull segment id -> skin shader region
const SKIN_REGION = {
  head: "head", neck: "trunk", chest: "trunk", abdomen: "trunk", pelvis: "trunk",
  upper_arm_L: "arm_L", forearm_L: "arm_L", hand_L: "arm_L",
  upper_arm_R: "arm_R", forearm_R: "arm_R", hand_R: "arm_R",
  thigh_L: "leg_L", leg_L: "leg_L", foot_L: "leg_L",
  thigh_R: "leg_R", leg_R: "leg_R", foot_R: "leg_R",
};

// structure region (+side) -> rig bone, for attaching internals so they animate with the limb
function regionToBone(region, side) {
  const s = side === "left" ? "L" : side === "right" ? "R" : (side === "L" || side === "R" ? side : "");
  const r = region.replace("{s}", "").replace(/_$/, "");
  const suf = s ? "_" + s : "";
  if (["head", "face", "scalp"].includes(r)) return "head";
  if (r === "neck") return "neck";
  if (["chest"].includes(r)) return "chest";
  if (["spine"].includes(r)) return "chest";
  if (["abdomen", "lower_back"].includes(r)) return "spine";
  if (["pelvis", "hip", "groin", "buttock", "buttocks", "perineum"].includes(r)) return "hips";
  if (["shoulder", "axilla", "upper_arm"].includes(r)) return "upper_arm" + suf;
  if (["elbow", "forearm"].includes(r)) return "forearm" + suf;
  if (["hand"].includes(r)) return "hand" + suf;
  if (["thigh"].includes(r)) return "thigh" + suf;
  if (["knee", "leg"].includes(r)) return "shin" + suf;
  if (["ankle", "foot"].includes(r)) return "foot" + suf;
  return "chest";
}

// gross body pose -> body-group transform. The body group pivots about the floor origin (between
// the feet), so a lying pose tips the whole casualty down and lifts it by half its thickness to
// rest on the ground; `lying` drives the camera re-frame between an upright and a supine view.
const POSE_XFORM = {
  supine:   { rx: -Math.PI / 2, rz: 0,        y: 0.16, z: 0.80, lying: true },
  prone:    { rx:  Math.PI / 2, rz: 0,        y: 0.16, z: -0.80, lying: true },
  recovery: { rx: -Math.PI / 2, rz: 0.9,      y: 0.22, z: 0.80, lying: true },
  sitting:  { rx: -0.35,        rz: 0,        y: 0.0,  z: 0.0,  lying: false },
  standing: { rx: 0,            rz: 0,        y: 0.0,  z: 0.0,  lying: false },
};

const KIND_MAT = {
  bone: { color: 0xe8e3d4, rough: 0.85, metal: 0.0 },
  spinal_segment: { color: 0xd8d0f0, rough: 0.7 },
  nerve: { color: 0xf4d94a, rough: 0.5 },
  organ: { color: 0x9a4a4a, rough: 0.6, opacity: 0.92 },
  brain_region: { color: 0xc98fb0, rough: 0.6 },
  muscle_compartment: { color: 0x7a2e2e, rough: 0.7, opacity: 0.85 },
  ligament: { color: 0xc0b8a8, rough: 0.8 },
};

export class Scene3D {
  constructor(canvas, hintEl) {
    this.canvas = canvas;
    this.hintEl = hintEl;
    this.xray = false;
    this.built = false;
    this.bones = {};
    this.skinMats = {};
    this.internals = [];        // {mesh, kind}
    this.skinMeshes = [];       // for picking
    this.woundMarkers = new THREE.Group();
    this.woundTracks = new THREE.Group(); // internal wound-track cylinders, shown in x-ray
    this.deviceMarkers = new THREE.Group();
    this.volumes = new THREE.Group(); // hematoma / pleural
    this.highlights = new THREE.Group(); // log->3D linking markers
    this.aim = [];
    this._woundMeshes = [];     // wound marker groups, for the emissive pulse
    this._woundKey = null;      // rebuild surface wounds/tracks only when the wound set changes
    this._dmgKey = null;        // re-apply x-ray damage highlight only when damage changes
    this._dmgApplied = [];      // internals currently tinted as damaged (for cheap restore)
    this._breathMeshes = [];    // trunk skin capsules that expand with respiration
    this._springs = {};         // bone -> current euler {x,y,z}
    this._t = 0;
    this._pickCb = null;
    this._lastFrame = null;

    const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
    r.setClearColor(0x0a0e14, 1);
    this.renderer = r;
    this.scene = new THREE.Scene();
    this.scene.fog = new THREE.Fog(0x0a0e14, 3.2, 6.5);
    this.camera = new THREE.PerspectiveCamera(45, 1, 0.05, 100);
    this.camera.position.set(1.6, 1.1, 2.6);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.target.set(0, 0.95, 0);
    this.controls.enableDamping = true;
    this.controls.minDistance = 0.6;
    this.controls.maxDistance = 6;

    this.scene.add(new THREE.HemisphereLight(0xcfe0ff, 0x30241c, 1.1));
    const key = new THREE.DirectionalLight(0xffffff, 1.4);
    key.position.set(2, 4, 3);
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x6688ff, 0.5);
    rim.position.set(-3, 2, -2);
    this.scene.add(rim);

    // ground + pool
    const ground = new THREE.Mesh(
      new THREE.CircleGeometry(2.2, 48).rotateX(-Math.PI / 2),
      new THREE.MeshStandardMaterial({ color: 0x11161f, roughness: 1 }));
    ground.position.y = 0;
    this.scene.add(ground);
    this.pool = new THREE.Mesh(
      new THREE.CircleGeometry(1, 40).rotateX(-Math.PI / 2),
      new THREE.MeshStandardMaterial({ color: 0x5a0d10, roughness: 0.3, transparent: true, opacity: 0.0 }));
    this.pool.position.y = 0.003; this.pool.scale.setScalar(0.001);
    this.scene.add(this.pool);

    // the body group carries the rig and everything attached to the body (wounds, devices, x-ray
    // volumes, highlight rings) so a single pose transform lays the whole casualty down together.
    // Ground, blood pool and the arterial spurt stay in world space (world gravity, fixed floor).
    this.body = new THREE.Group();
    this.body.add(this.woundMarkers, this.woundTracks, this.deviceMarkers, this.volumes, this.highlights);
    this.scene.add(this.body);
    this._pose = "standing";               // current target pose (derived from the frame state)
    this._poseCur = { rx: 0, rz: 0, y: 0, z: 0 }; // lerped transform actually applied
    this._poseKey = null;                  // last applied pose, to detect category changes
    this._camRamp = 0;                     // >0 while a pose change re-frames the camera

    this._spurt = this._makeSpurt();
    this.scene.add(this._spurt.points);

    this._onResize = () => this.resize();
    window.addEventListener("resize", this._onResize);
    canvas.addEventListener("pointerdown", (e) => this._pick(e));
    this.resize();
    this._raf = this._render.bind(this);
    requestAnimationFrame(this._raf);
  }

  // ---------------------------------------------------------------- build
  build(geo) {
    if (this.built) this._disposeBody();
    this.aim = geo.aim_points || [];
    this.rig = new THREE.Group();
    this.body.add(this.rig);

    // bone origins from hull segments
    const originOf = {};
    for (const seg of geo.hull) {
      const info = RIG[seg.rig]; if (!info) continue;
      const sh = seg.shapes[0];
      const a = new THREE.Vector3(sh[0], sh[1], sh[2]), b = new THREE.Vector3(sh[3], sh[4], sh[5]);
      let o;
      if (info.pivot === "top") o = a.y >= b.y ? a : b;
      else if (info.pivot === "bottom") o = a.y <= b.y ? a : b;
      else o = a.clone().add(b).multiplyScalar(0.5);
      originOf[seg.rig] = o.clone();
    }
    // fallbacks for any missing bone
    for (const name of Object.keys(RIG)) if (!originOf[name]) originOf[name] = new THREE.Vector3(0, 0.95, 0);
    this._origin = originOf;

    // build bone groups parented per RIG, positioned at (origin - parentOrigin)
    const made = {};
    const ensure = (name) => {
      if (made[name]) return made[name];
      const g = new THREE.Group(); g.name = name;
      const info = RIG[name];
      const parentOrigin = info.parent ? originOf[info.parent] : new THREE.Vector3();
      g.position.copy(originOf[name]).sub(parentOrigin);
      (info.parent ? ensure(info.parent) : this.rig).add(g);
      made[name] = g; this.bones[name] = g;
      this._springs[name] = { x: 0, y: 0, z: 0 };
      return g;
    };
    for (const name of Object.keys(RIG)) ensure(name);

    // skin materials per region
    for (const region of ["head", "trunk", "arm_L", "arm_R", "leg_L", "leg_R"]) {
      this.skinMats[region] = this._skinMaterial();
    }
    // skin hull meshes
    this._breathMeshes = [];
    for (const seg of geo.hull) {
      const bone = this.bones[seg.rig] || this.bones.hips;
      const region = SKIN_REGION[seg.id] || "trunk";
      for (const sh of seg.shapes) {
        const m = this._capsule(sh, this.skinMats[region], originOf[seg.rig] || new THREE.Vector3());
        m.userData = { region: seg.id, skinRegion: region };
        bone.add(m); this.skinMeshes.push(m);
        // respiration expands the chest (and, less, the abdomen) skin capsules directly, so the
        // breath is visible without the parent bone carrying the head and arms along with it.
        if (seg.id === "chest") this._breathMeshes.push({ mesh: m, k: 1.0 });
        else if (seg.id === "abdomen") this._breathMeshes.push({ mesh: m, k: 0.55 });
      }
    }
    // internals — structures with side "both" are authored for the left side and mirrored to the
    // right (anatomy frame convention); explicit L/R structures are placed as authored.
    for (const st of geo.structures) {
      if (st.kind === "eye") { this._buildEye(st, originOf); continue; }
      const mat = this._kindMaterial(st);
      const instances = st.side === "both"
        ? [["L", false], ["R", true]]
        : st.side === "L" || st.side === "R" ? [[st.side, false]] : [["mid", false]];
      for (const [boneSide, mirror] of instances) {
        const boneName = regionToBone(st.region, boneSide);
        const bone = this.bones[boneName] || this.bones.hips;
        const origin = originOf[boneName] || new THREE.Vector3();
        for (const sh0 of st.shapes) {
          const sh = mirror ? [-sh0[0], sh0[1], sh0[2], -sh0[3], sh0[4], sh0[5], sh0[6]] : sh0;
          const m = this._capsule(sh, mat, origin);
          m.visible = false; m.userData = { kind: st.kind, id: st.id };
          if (m.material.emissive) m.material.userData.baseEmissive = m.material.emissive.getHex();
          bone.add(m); this.internals.push({ mesh: m, kind: st.kind, id: st.id });
        }
      }
    }
    this._buildMouth();
    this.built = true;
    this.setXray(this.xray);
    this.frameCamera();
  }

  clearTransient() {
    this._poolTarget = 0; this.pool.scale.setScalar(0.001); this.pool.material.opacity = 0;
    this.woundMarkers.clear(); this.woundTracks.clear(); this.deviceMarkers.clear();
    this._woundMeshes = []; this._woundKey = null;
    for (const it of this._dmgApplied) {
      const m = it.mesh.material;
      if (m.emissive) m.emissive.setHex(m.userData.baseEmissive || 0x000000);
      m.emissiveIntensity = 1.0;
    }
    this._dmgApplied = []; this._dmgKey = null;
    this._spurtSites = [];
    this.clearHighlight();
  }

  clearHighlight() { this.highlights.clear(); this._hlRings = null; }

  // Link a log event to the body: place a pulsing ring at each referenced region/aim point and
  // reveal internals. `refs` are free-text or aim-point names from the event log; we match any
  // token against known aim points / bones. Returns the number of markers placed.
  highlight(refs) {
    this.clearHighlight();
    if (!this.built || !refs || !refs.length) return 0;
    const seen = {};
    const rings = [];
    for (const ref of refs) {
      const r = String(ref);
      // candidate tokens: the whole ref, plus each whitespace/parenthesis-delimited word
      const cands = [r];
      for (const tok of r.split(/[\s(),]+/)) if (tok) cands.push(tok);
      let pos = null;
      for (const c of cands) { pos = this._aimPos(c); if (pos) { if (seen[c]) { pos = null; break; } seen[c] = 1; break; } }
      if (!pos) continue;
      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(0.11, 0.012, 10, 28),
        new THREE.MeshBasicMaterial({ color: 0xffd24a, transparent: true, opacity: 0.9, depthTest: false }));
      ring.position.copy(pos);
      ring.renderOrder = 10;
      this.highlights.add(ring);
      rings.push(ring);
    }
    if (rings.length) {
      if (!this.xray) { this.setXray(true); }
      this._hlRings = rings;
      // aim the camera at the first marker (ring positions are body-local -> world for the target)
      const t0 = this.body.localToWorld(rings[0].position.clone());
      this.controls.target.lerp(t0, 0.6);
      this.controls.update();
    }
    return rings.length;
  }

  frameCamera() {
    this.controls.target.set(0, 0.95, 0);
    this.camera.position.set(1.4, 1.15, 2.4);
    this.controls.update();
  }

  // Choose the displayed body pose from the patient's state rather than the engine's gross pose
  // field (which defaults to supine for every casualty): the patient stands while alert or voice-
  // responsive and collapses when only pain-responsive, unresponsive, arrested or dead -- so you
  // watch them go down as consciousness fails. An explicit placement (recovery/prone/seated, e.g.
  // after an intervention) is honoured as-is.
  _displayPose(f) {
    // the engine now drives posture (a casualty collapses supine when consciousness fails; it is
    // a one-way latch, so they stay down) and the hydrostatic column loads the circulation; just
    // mirror it here, falling back to the old consciousness heuristic only for a pose-less frame.
    if (f.pose) return f.pose;
    const avpu = (f.avpu || "A").toUpperCase();
    const gcs = f.gcs && f.gcs.total != null ? f.gcs.total : 15;
    const down = (f.status || 0) !== 0 || avpu === "P" || avpu === "U" || gcs <= 8;
    return down ? "supine" : "standing";
  }

  // Lay the body out according to the chosen pose, lerping so a collapse reads as the patient going
  // down rather than snapping flat, and re-frame the camera when the pose crosses upright<->lying.
  _applyPose(dt) {
    const tgt = POSE_XFORM[this._pose] || POSE_XFORM.standing;
    const c = this._poseCur;
    const k = Math.min(1, 3.5 * dt); // ~0.3 s to settle into the pose
    c.rx += (tgt.rx - c.rx) * k;
    c.rz += (tgt.rz - c.rz) * k;
    c.y += (tgt.y - c.y) * k;
    c.z += (tgt.z - c.z) * k;
    this.body.rotation.set(c.rx, 0, c.rz);
    this.body.position.set(0, c.y, c.z);
    if (this._poseKey !== this._pose) {
      const was = this._poseKey ? POSE_XFORM[this._poseKey] : null;
      this._poseKey = this._pose;
      if (!was || was.lying !== tgt.lying) this._camRamp = 1.0; // re-frame on upright<->lying change
    }
    if (this._camRamp > 0) {
      this._camRamp = Math.max(0, this._camRamp - dt / 0.8);
      const wantT = tgt.lying ? new THREE.Vector3(0, 0.18, 0) : new THREE.Vector3(0, 0.95, 0);
      const wantP = tgt.lying ? new THREE.Vector3(1.05, 1.3, 1.7) : new THREE.Vector3(1.4, 1.15, 2.4);
      const a = Math.min(1, 3 * dt);
      this.controls.target.lerp(wantT, a);
      this.camera.position.lerp(wantP, a);
      this.controls.update();
    }
  }

  // ---------------------------------------------------------------- materials
  _skinMaterial() {
    const mat = new THREE.MeshStandardMaterial({ color: 0xc69a82, roughness: 0.72, metalness: 0.0 });
    mat.userData.u = {
      uPallor: { value: 0 }, uCyanosis: { value: 0 }, uMottle: { value: 0 },
      uFlush: { value: 0 }, uSweat: { value: 0 }, uWet: { value: 0 }, uBurn: { value: 0 },
    };
    mat.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, mat.userData.u);
      shader.vertexShader = shader.vertexShader
        .replace("#include <common>", "#include <common>\nvarying vec3 vLocalPos;")
        .replace("#include <begin_vertex>", "#include <begin_vertex>\nvLocalPos = position;");
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>",
          "#include <common>\nvarying vec3 vLocalPos;\n" +
          "uniform float uPallor;uniform float uCyanosis;uniform float uMottle;uniform float uFlush;uniform float uSweat;uniform float uWet;uniform float uBurn;\n" +
          "float hnoise(vec3 p){return fract(sin(dot(p,vec3(12.9898,78.233,37.719)))*43758.5453);}")
        .replace("#include <color_fragment>",
          "#include <color_fragment>\n" +
          "vec3 sk = diffuseColor.rgb;\n" +
          "sk = mix(sk, vec3(0.86,0.80,0.78), uPallor*0.8);\n" +           // pallor
          "sk = mix(sk, vec3(0.30,0.36,0.62), uCyanosis*0.85);\n" +        // cyanosis
          "sk = mix(sk, vec3(0.80,0.33,0.30), uFlush*0.6);\n" +            // flush
          "float n = hnoise(floor(vLocalPos*42.0));\n" +
          "float mott = smoothstep(0.55,1.0,n)*uMottle;\n" +
          "sk = mix(sk, vec3(0.42,0.20,0.36), mott*0.7);\n" +             // mottling
          "sk = mix(sk, vec3(0.18,0.13,0.11), uBurn*0.8);\n" +           // burn char
          "diffuseColor.rgb = sk;");
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <roughnessmap_fragment>",
          "#include <roughnessmap_fragment>\nroughnessFactor *= (1.0 - 0.5*max(uSweat,uWet));");
    };
    return mat;
  }

  _kindMaterial(st) {
    if (st.kind === "vessel") {
      const vein = /vein|_v_|venous|vena|jugular|cava|portal/i.test(st.id);
      return new THREE.MeshStandardMaterial({ color: vein ? 0x3a66c0 : 0xc0352f, roughness: 0.5,
        transparent: true, opacity: 0.95 });
    }
    const def = KIND_MAT[st.kind] || { color: 0x999999, rough: 0.7 };
    const m = new THREE.MeshStandardMaterial({ color: def.color, roughness: def.rough != null ? def.rough : 0.7,
      metalness: def.metal || 0 });
    if (def.opacity != null) { m.transparent = true; m.opacity = def.opacity; }
    return m;
  }

  _capsule(sh, material, boneOrigin) {
    const p1 = new THREE.Vector3(sh[0], sh[1], sh[2]);
    const p2 = new THREE.Vector3(sh[3], sh[4], sh[5]);
    const r = Math.max(0.004, sh[6]);
    const len = Math.max(0.0001, p1.distanceTo(p2));
    const geo = new THREE.CapsuleGeometry(r, len, 4, 10);
    const mesh = new THREE.Mesh(geo, material);
    const mid = p1.clone().add(p2).multiplyScalar(0.5);
    mesh.position.copy(mid).sub(boneOrigin);
    const dir = p2.clone().sub(p1).normalize();
    if (dir.lengthSq() > 0) mesh.quaternion.setFromUnitVectors(Y, dir);
    return mesh;
  }

  _buildEye(st, originOf) {
    const sh = st.shapes[0];
    const pos = new THREE.Vector3((sh[0] + sh[3]) / 2, (sh[1] + sh[4]) / 2, (sh[2] + sh[5]) / 2);
    const head = this.bones.head;
    const eye = new THREE.Group();
    eye.position.copy(pos).sub(originOf.head || new THREE.Vector3());
    const r = Math.max(0.011, sh[6]);
    const ball = new THREE.Mesh(new THREE.SphereGeometry(r, 18, 14),
      new THREE.MeshStandardMaterial({ color: 0xf6f2ec, roughness: 0.25, emissive: 0x201d18, emissiveIntensity: 0.6 }));
    const iris = new THREE.Mesh(new THREE.CircleGeometry(r * 0.78, 20),
      new THREE.MeshStandardMaterial({ color: 0x3a2a1c, roughness: 0.35 }));
    iris.position.z = r * 0.96;
    const pupil = new THREE.Mesh(new THREE.CircleGeometry(r * 0.42, 18),
      new THREE.MeshBasicMaterial({ color: 0x040404 }));
    pupil.position.z = 0.0008; iris.add(pupil);
    const lid = new THREE.Mesh(new THREE.SphereGeometry(r * 1.1, 18, 9, 0, Math.PI * 2, 0, Math.PI / 2),
      new THREE.MeshStandardMaterial({ color: 0xc69a82, roughness: 0.72 }));
    eye.add(ball, iris); eye.add(lid);
    eye.scale.setScalar(1.35); // placeholder eyes read a little large so the reaction is legible
    head.add(eye);
    const left = pos.x >= 0;
    this[left ? "eyeL" : "eyeR"] = { group: eye, iris, pupil, lid, baseR: r };
  }

  // A simple mouth on the face (placeholder art) so slack jaw and agonal gasps are visible. Built
  // from the two eye positions so it sits correctly without needing the head geometry.
  _buildMouth() {
    if (!this.eyeL || !this.eyeR) { this.mouth = null; return; }
    const pl = this.eyeL.group.position, pr = this.eyeR.group.position;
    const midY = (pl.y + pr.y) / 2;
    const span = Math.max(0.03, Math.abs(pl.x - pr.x));
    const z = Math.max(pl.z, pr.z) * 0.98;
    const baseY = midY - span * 0.95;
    const grp = new THREE.Group();
    grp.position.set(0, baseY, z);
    const mesh = new THREE.Mesh(new THREE.SphereGeometry(span * 0.34, 16, 12),
      new THREE.MeshStandardMaterial({ color: 0x300e0e, roughness: 0.85 }));
    mesh.scale.set(1.0, 0.22, 0.45); // a thin closed slit at rest
    grp.add(mesh);
    this.bones.head.add(grp);
    this.mouth = { group: grp, mesh, baseY };
  }

  // ---------------------------------------------------------------- xray
  setXray(on) {
    this.xray = on;
    for (const region in this.skinMats) {
      const m = this.skinMats[region];
      m.transparent = on; m.opacity = on ? 0.14 : 1.0; m.depthWrite = !on; m.needsUpdate = true;
    }
    for (const it of this.internals) it.mesh.visible = on;
    this.volumes.visible = on;
    this.woundTracks.visible = on; // the track through the body reads only against the internals
  }

  // ---------------------------------------------------------------- frame
  setFrame(f) {
    this._lastFrame = f;
    if (!this.built || !f || !f.vitals) return;
    this._pose = this._displayPose(f); // engine posture: upright until consciousness fails, then down
    this._applySkin(f.skin || {});
    this._updateWounds(f.wounds || [], f.bleeding || []);
    this._updateDamage(f.damage || []);
    this._updateDevices(f.devices || []);
    this._updatePool(f);
    if (this.hintEl) {
      const v = f.vitals;
      this.hintEl.textContent = `#${f.patient_id} ${f.status_label || ""} · ${this._pose}` +
        (this.xray ? " · x-ray" : "");
    }
  }

  _applySkin(skin) {
    const map = { head: "head", trunk: "trunk", arm_L: "arm_L", arm_R: "arm_R", leg_L: "leg_L", leg_R: "leg_R" };
    for (const region in this.skinMats) {
      const s = skin[map[region]] || skin.trunk || {};
      const u = this.skinMats[region].userData.u;
      u.uPallor.value = s.pallor || 0; u.uCyanosis.value = s.cyanosis || 0;
      u.uMottle.value = s.mottling || 0; u.uFlush.value = s.flush || 0;
      u.uSweat.value = s.sweat || 0; u.uWet.value = s.wetness || 0;
    }
  }

  _updatePool(f) {
    // ground blood pool grows with external loss fraction surfaced via bleeding rates + time
    let ext = 0;
    for (const b of (f.bleeding || [])) if (b.destination === "external") ext += b.rate_ml_min || 0;
    this._poolTarget = Math.min(1.2, (this._poolTarget || 0) * 0.999 + ext * 0.0004);
    const s = Math.max(0.001, this._poolTarget);
    this.pool.scale.setScalar(s);
    this.pool.material.opacity = Math.min(0.85, s * 0.9);
  }

  _updateWounds(wounds, bleeding) {
    // Rebuild the surface wounds and internal tracks only when the wound set changes (cheap per
    // frame, and avoids any flicker). Each wound is seated where its track actually pierces the
    // skin (rig-frame pos = body-local, since the rig sits at the body origin) and oriented to the
    // surface normal, styled by kind/mechanism so you can read entry vs exit vs slit vs charring.
    const key = wounds.map((w) => `${w.id}:${w.kind}:${w.dressing}:${(w.size_mm || 0) | 0}`).join("|");
    if (key !== this._woundKey) {
      this._woundKey = key;
      this.woundMarkers.clear();
      this.woundTracks.clear();
      this._woundMeshes = [];
      const byInj = {};
      for (const w of wounds) {
        const pos = this._woundPos(w);
        if (!pos) continue;
        const g = this._surfaceWound(w, pos);
        this.woundMarkers.add(g);
        this._woundMeshes.push(g);
        (byInj[w.injury_id] = byInj[w.injury_id] || []).push({ w, pos });
      }
      for (const inj in byInj) this._buildTrack(byInj[inj]);
      this.woundTracks.visible = this.xray;
    }
    // arterial spurt from pulsatile external bleeds, synced to cardiac phase
    this._spurtSites = [];
    for (const b of bleeding) {
      if (b.pulsatile && b.destination === "external" && !b.controlled) {
        const p = this._aimPos(b.region);
        // spurt particles live in world space (world gravity); project the body-local site out
        if (p) this._spurtSites.push({ p: this.body.localToWorld(p.clone()), rate: b.rate_ml_min || 0 });
      }
    }
  }

  // body-local position of a wound: its true entry/exit point when the engine gives one, else the
  // region aim point (both are already body-local, so no transform is needed).
  _woundPos(w) {
    const p = w.pos;
    if (p && Math.abs(p[0]) + Math.abs(p[1]) + Math.abs(p[2]) > 1e-3) {
      return new THREE.Vector3(p[0], p[1], p[2]);
    }
    return this._aimPos(w.region);
  }

  // deterministic 0..1 from an integer id, so irregular wounds don't jitter between frames
  _hash01(n) {
    const x = Math.sin((n + 1) * 12.9898) * 43758.5453;
    return x - Math.floor(x);
  }

  // A wound seated on the skin and oriented to the surface normal. Entry = small dark punched hole
  // with an abrasion collar; exit = larger, ragged, bloodier; stab/laceration = a slit; burn = a
  // dull charred patch; amputation = a broad raw stump face. A faint blood stain rings each one.
  _surfaceWound(w, pos) {
    const g = new THREE.Group();
    const na = w.normal || [0, 0, 1];
    const n = new THREE.Vector3(na[0], na[1], na[2]);
    if (n.lengthSq() < 1e-6) n.set(0, 0, 1); else n.normalize();
    g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), n);
    g.position.copy(pos).addScaledVector(n, 0.006); // seat just proud of the skin
    const kind = w.kind || "entry";
    const mech = w.mechanism || "";
    const burn = /burn/.test(kind);
    const isExit = kind === "exit";
    const isSlit = kind === "laceration" && /stab|blade|knife/.test(mech);
    const isAmp = kind === "amputation";
    const sizeM = Math.max(0.011, Math.min(0.055, (w.size_mm || 8) / 1000));
    const rot = this._hash01(w.id) * Math.PI;

    // blood soak (skipped for a dry charred burn)
    if (!burn) {
      const stainR = sizeM * (isAmp ? 3.4 : isExit ? 3.0 : 2.2);
      const stain = new THREE.Mesh(new THREE.CircleGeometry(stainR, 22),
        new THREE.MeshBasicMaterial({ color: 0x5a0909, transparent: true, opacity: 0.4, depthWrite: false }));
      stain.position.z = 0.0006; stain.rotation.z = rot; stain.renderOrder = 7;
      g.add(stain);
    }
    // abrasion / bruise / char collar hugging the wound
    const collar = new THREE.Mesh(new THREE.RingGeometry(sizeM * 0.85, sizeM * (isExit ? 1.7 : 1.45), 22),
      new THREE.MeshBasicMaterial({ color: burn ? 0x180d05 : 0x3a1310, transparent: true,
        opacity: 0.85, depthWrite: false }));
    collar.position.z = 0.0016; collar.renderOrder = 8;
    g.add(collar);
    // wound bed
    let bed;
    if (isSlit) {
      bed = new THREE.Mesh(new THREE.CircleGeometry(sizeM, 18),
        new THREE.MeshStandardMaterial({ color: 0x5a0c0c, roughness: 0.34, emissive: 0x2a0505, emissiveIntensity: 0.5 }));
      bed.scale.set(0.32, 1.9, 1); bed.rotation.z = rot;
    } else if (isAmp) {
      bed = new THREE.Mesh(new THREE.CircleGeometry(sizeM * 1.4, 11),
        new THREE.MeshStandardMaterial({ color: 0x4a0808, roughness: 0.42, emissive: 0x220303, emissiveIntensity: 0.5 }));
      bed.rotation.z = rot;
    } else {
      // round hole; the exit is larger and irregular (coarse ngon, slightly squashed)
      bed = new THREE.Mesh(new THREE.CircleGeometry(sizeM * (isExit ? 1.55 : 1.0), isExit ? 8 : 18),
        new THREE.MeshStandardMaterial({ color: burn ? 0x241106 : (isExit ? 0x6a0e0e : 0x3a0606),
          roughness: burn ? 0.92 : 0.3, emissive: burn ? 0x0a0402 : 0x330606, emissiveIntensity: burn ? 0.0 : 0.55 }));
      bed.rotation.z = rot;
      if (isExit) bed.scale.set(1.0, 0.82 + 0.3 * this._hash01(w.id + 7), 1);
    }
    bed.position.z = 0.003; bed.renderOrder = 9;
    g.add(bed);
    g.userData = { core: bed, burn };
    return g;
  }

  // The internal wound track for one injury: a translucent cylinder from entry to exit (shown in
  // x-ray). A blade / entry-only wound gets a short stub driven inward along its normal.
  _buildTrack(ws) {
    let a, b;
    if (ws.length >= 2) {
      const entry = ws.find((x) => x.w.kind !== "exit") || ws[0];
      const exit = ws.find((x) => x.w.kind === "exit") || ws[ws.length - 1];
      a = entry.pos; b = exit.pos;
    } else {
      const w = ws[0].w; a = ws[0].pos;
      const n = new THREE.Vector3(...(w.normal || [0, 0, 1]));
      if (n.lengthSq() < 1e-6) n.set(0, 0, 1); else n.normalize();
      const depth = Math.max(0.05, Math.min(0.28, (w.size_mm || 10) / 70));
      b = a.clone().addScaledVector(n, -depth);
    }
    const dir = b.clone().sub(a);
    const len = dir.length();
    if (len < 1e-4) return;
    const cyl = new THREE.Mesh(
      new THREE.CylinderGeometry(0.01, 0.01, len, 10, 1, true),
      new THREE.MeshBasicMaterial({ color: 0xffe24a, transparent: true, opacity: 0.85,
        depthTest: false, side: THREE.DoubleSide })); // bright yellow, drawn over internals so the
    // bullet path reads even when it runs away from the camera through dark-red organs
    cyl.position.copy(a).addScaledVector(dir, 0.5);
    cyl.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
    cyl.renderOrder = 12;
    this.woundTracks.add(cyl);
  }

  // Highlight injured internal structures in x-ray by tinting each damaged structure's own material
  // (every structure has its own material instance) emissive, scaled by severity, coloured by what
  // it is: bone fractures glow warm, vessels and organs red, nerves yellow. Restores on change.
  _updateDamage(damage) {
    const key = damage.map((d) => `${d.id}:${d.severity}`).join("|");
    if (key === this._dmgKey) return;
    this._dmgKey = key;
    for (const it of this._dmgApplied) {
      const m = it.mesh.material;
      if (m.emissive) m.emissive.setHex(m.userData.baseEmissive || 0x000000);
      m.emissiveIntensity = 1.0;
    }
    this._dmgApplied = [];
    const byId = {};
    for (const d of damage) if (!byId[d.id] || d.severity > byId[d.id].severity) byId[d.id] = d;
    for (const it of this.internals) {
      const d = byId[it.id];
      if (!d || d.severity < 0.12) continue;
      const m = it.mesh.material;
      if (!m.emissive) continue;
      m.emissive.setHex(this._damageColor(it.kind, d.type));
      m.emissiveIntensity = 0.5 + 1.7 * d.severity;
      this._dmgApplied.push(it);
    }
  }

  _damageColor(kind, type) {
    // chosen for contrast against each structure's own base colour in x-ray: a cracked (pale) bone
    // glows hot orange, a severed vessel magenta, damaged organs red, nerves yellow.
    if (type === "fracture" || type === "open_fracture" || kind === "bone") return 0xff5a1e;
    if (type === "transection") return 0xff3cc8;
    if (kind === "vessel") return 0xff2222;
    if (kind === "nerve") return 0xf2e24a;
    if (kind === "spinal_segment") return 0xb98cff;
    return 0xff3a28; // organ / soft tissue
  }

  _updateDevices(devices) {
    this.deviceMarkers.clear();
    for (const d of devices) {
      const p = this._aimPos(d.target) || this._aimPos(d.kind);
      const mk = new THREE.Mesh(new THREE.TorusGeometry(0.06, 0.016, 8, 16),
        new THREE.MeshStandardMaterial({ color: 0x2b6cff, roughness: 0.4, metalness: 0.3 }));
      if (p) { mk.position.copy(p); this.deviceMarkers.add(mk); }
    }
  }

  _aimPos(region) {
    // returns body-LOCAL coordinates (markers are children of this.body, so they follow the pose)
    if (!region) return null;
    // nearest aim point by name, else by hull segment origin
    for (const a of this.aim) if (a.name === region) return new THREE.Vector3(a.origin[0], a.origin[1], Math.max(0.05, a.origin[2] * 0.15));
    // approximate: use bone origin if the region maps to a bone (convert world -> body-local)
    const bone = this.bones[region];
    if (bone) { const v = new THREE.Vector3(); bone.getWorldPosition(v); return this.body.worldToLocal(v); }
    return null;
  }

  // ---------------------------------------------------------------- animation
  _animate(dt, f) {
    this._t += dt;
    if (!f) return;
    const breathing = f.breathing || {};
    const motor = f.motor || {};
    const posture = motor.posture || "none";
    const tremor = motor.tremor || {};
    const seiz = tremor.seizure_jerk_hz || 0;

    // target bone rotations
    const targets = {};
    for (const k in RIG) targets[k] = { x: 0, y: 0, z: 0 };
    if (posture === "decorticate") { // arms flexed to chest, legs extended
      targets.upper_arm_L = { x: -0.5, y: 0, z: 0.5 }; targets.forearm_L = { x: -1.6, y: 0, z: 0 };
      targets.upper_arm_R = { x: -0.5, y: 0, z: -0.5 }; targets.forearm_R = { x: -1.6, y: 0, z: 0 };
    } else if (posture === "decerebrate") { // arms extended + internally rotated
      targets.upper_arm_L = { x: 0.3, y: 0, z: -0.3 }; targets.forearm_L = { x: 0.2, y: 0.8, z: 0 };
      targets.upper_arm_R = { x: 0.3, y: 0, z: 0.3 }; targets.forearm_R = { x: 0.2, y: -0.8, z: 0 };
    } else if (posture === "flaccid") {
      targets.upper_arm_L = { x: 0, y: 0, z: 0.15 }; targets.upper_arm_R = { x: 0, y: 0, z: -0.15 };
      targets.neck = { x: 0.25, y: 0.1, z: 0 };
    }
    // seizure tonic: whole-body stiffening + head version
    if (seiz > 0) { targets.neck = { x: -0.15, y: 0.2, z: 0 }; targets.chest = { x: 0.1, y: 0, z: 0 }; }

    // critically-damped spring toward posture targets; stiffness from tone
    for (const k in RIG) {
      const sp = this._springs[k]; const tg = targets[k];
      const stiff = 10 - 7 * (posture === "flaccid" ? 0.9 : 0.2);
      for (const ax of ["x", "y", "z"]) sp[ax] += (tg[ax] - sp[ax]) * Math.min(1, stiff * dt);
    }

    // Involuntary motion is deliberately minimal so the body reads as still: only breathing, the
    // eyes and the face move at rest. Shivering (cold) is a fine whole-body tremor, and a seizure is
    // overt clonus. Fine adrenergic tremor and myoclonic jerks are NOT animated — at this fidelity
    // they read as distracting jitter rather than a sign; the signs layer reports them in text.
    const shiver = tremor.shiver || 0;
    const shiverAmp = shiver > 0.12 ? 0.035 * shiver : 0; // visible only once genuinely shivering
    const wShiver = 2 * Math.PI * 8;
    // clonic seizure jerks: sharp, slow, on the limbs
    const jerk = seiz > 0 ? Math.max(0, Math.sin(2 * Math.PI * seiz * this._t)) ** 3 * 0.5 : 0;

    for (const k in this.bones) {
      const sp = this._springs[k];
      // shiver trembles the whole body (not the root); otherwise the bones hold their spring pose
      const n = (shiverAmp && k !== "hips") ? Math.sin(wShiver * this._t + k.length) * shiverAmp : 0;
      const jk = (jerk && /arm|forearm|hand|thigh|shin|foot/.test(k)) ? jerk * Math.sin(k.length * 2.1) : 0;
      this.bones[k].rotation.set(sp.x + n + jk, sp.y + n * 0.4, sp.z + n * 0.7);
    }

    // breathing: expand the trunk skin capsules in AP (and a little laterally) so the chest rises
    // and falls on its own, without the parent bone dragging the head and arms with it. The waveform
    // follows the pattern: smooth tidal normally, sharp deep infrequent gasps when agonal/ataxic,
    // and no chest motion at all during apnea.
    const phase = breathing.phase != null ? breathing.phase : 0;
    const exc = (breathing.sides && breathing.sides.length)
      ? (breathing.sides.reduce((a, s) => a + (s.excursion || 0), 0) / breathing.sides.length) : 0.3;
    const sb = Math.sin(2 * Math.PI * phase);
    const pattern = (breathing.pattern || "").toLowerCase();
    const apneic = (breathing.apnea_s || 0) > 3 || (breathing.rr || 0) < 2;
    const agonal = pattern.indexOf("agonal") >= 0 || pattern.indexOf("ataxic") >= 0;
    let wave, depth;
    if (apneic) { wave = 0; depth = 0; }                               // apnea: chest still
    else if (agonal) { wave = Math.max(0, sb) ** 3; depth = 0.17; }    // gasp: sharp, deep, rising only
    else { wave = sb; depth = 0.10; }                                  // tidal
    for (const bm of this._breathMeshes) {
      bm.mesh.scale.set(1 + 0.5 * depth * exc * bm.k * wave, 1, 1 + depth * exc * bm.k * wave);
    }

    // eyes
    this._animEyes(f);
    // face: slack jaw tilts the head back a little; the mouth opens with jaw slackness and gasps
    const face = f.face || {};
    const slack = face.slack_jaw || 0;
    if (this.bones.head) this.bones.head.rotation.x += slack * 0.12;
    if (this.mouth) {
      const gasp = apneic ? 0 : agonal ? Math.max(0, wave) : Math.max(0, sb) * 0.25;
      const open = Math.min(1, slack * 0.8 + gasp);
      this.mouth.mesh.scale.y = 0.22 + 1.7 * open;
      this.mouth.group.position.y = this.mouth.baseY - 0.025 * open; // jaw descends as it opens
    }

    // arterial spurt particles
    this._animSpurt(dt, f);

    // wound beds: a faint wet-sheen pulse so a fresh wound is findable without glowing like a beacon
    if (this._woundMeshes.length) {
      const pulse = 0.4 + 0.28 * (0.5 + 0.5 * Math.sin(2 * Math.PI * 0.9 * this._t));
      for (const g of this._woundMeshes) {
        if (g.userData.core && !g.userData.burn) g.userData.core.material.emissiveIntensity = pulse;
      }
    }

    // highlight rings pulse (log->3D link)
    if (this._hlRings) {
      const s = 1 + 0.25 * Math.sin(2 * Math.PI * 1.4 * this._t);
      const op = 0.55 + 0.35 * (0.5 + 0.5 * Math.sin(2 * Math.PI * 1.4 * this._t));
      for (const ring of this._hlRings) {
        ring.scale.setScalar(s);
        ring.material.opacity = op;
        ring.quaternion.copy(this.camera.quaternion); // face the camera
      }
    }
  }

  _animEyes(f) {
    const eyes = f.eyes || [];
    const face = f.face || {};
    const apply = (eye, d) => {
      if (!eye || !d) return;
      eye.group.rotation.y = THREE.MathUtils.degToRad(d.gaze_yaw_deg || 0);
      eye.group.rotation.x = THREE.MathUtils.degToRad(-(d.gaze_pitch_deg || 0));
      const pr = Math.max(0.12, Math.min(1, (d.pupil_mm || 4) / 8));
      eye.pupil.scale.setScalar(pr / 0.5);
      // lids: aperture 1 open -> lid up; eyes_closed from face overrides
      const ap = Math.min(d.lid_aperture != null ? d.lid_aperture : 1, 1 - (face.eyes_closed || 0));
      eye.lid.rotation.x = -Math.PI / 2 - (1 - Math.max(0, ap)) * 1.4;
    };
    apply(this.eyeL, eyes[0]);
    apply(this.eyeR, eyes[1] || eyes[0]);
  }

  _makeSpurt() {
    const N = 240;
    const g = new THREE.BufferGeometry();
    const pos = new Float32Array(N * 3);
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    const mat = new THREE.PointsMaterial({ color: 0xd11a1a, size: 0.02, transparent: true, opacity: 0.9, depthWrite: false });
    const points = new THREE.Points(g, mat);
    points.frustumCulled = false;
    return { points, pos, N, parts: [], head: 0 };
  }

  _animSpurt(dt, f) {
    const sp = this._spurt;
    const hr = (f.vitals && f.vitals.hr) || 60;
    const phase = ((this._t * hr) / 60) % 1;
    const systole = phase < 0.22;
    if (systole && this._spurtSites && this._spurtSites.length) {
      for (const site of this._spurtSites) {
        const n = Math.min(6, 1 + Math.floor(site.rate / 30));
        for (let i = 0; i < n; i++) {
          sp.parts[sp.head] = { p: site.p.clone(), v: new THREE.Vector3((Math.random() - 0.5) * 0.4, 0.2 + Math.random() * 0.6, 0.6 + Math.random() * 0.5), life: 0.8 };
          sp.head = (sp.head + 1) % sp.N;
        }
      }
    }
    for (let i = 0; i < sp.N; i++) {
      const pt = sp.parts[i];
      if (!pt || pt.life <= 0) { sp.pos[i * 3 + 1] = -999; continue; }
      pt.v.y -= 2.2 * dt; pt.p.addScaledVector(pt.v, dt); pt.life -= dt;
      sp.pos[i * 3] = pt.p.x; sp.pos[i * 3 + 1] = pt.p.y; sp.pos[i * 3 + 2] = pt.p.z;
    }
    sp.points.geometry.attributes.position.needsUpdate = true;
  }

  // ---------------------------------------------------------------- picking
  onPick(cb) { this._pickCb = cb; }
  _pick(e) {
    if (!this.built || !this._pickCb) return;
    const rect = this.canvas.getBoundingClientRect();
    const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    const ny = -((e.clientY - rect.top) / rect.height) * 2 + 1;
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(nx, ny), this.camera);
    const hits = ray.intersectObjects(this.skinMeshes, false);
    if (!hits.length) return;
    const h = hits[0].point;
    // aim points are in the body-local frame; bring the world hit there so posed bodies pick right
    const hl = this.body.worldToLocal(h.clone());
    // nearest aim point by distance from hit to the aim ray (origin,dir)
    let best = null, bestD = 1e9;
    for (const a of this.aim) {
      const o = new THREE.Vector3(a.origin[0], a.origin[1], a.origin[2]);
      const d = new THREE.Vector3(a.dir[0], a.dir[1], a.dir[2]).normalize();
      const w = hl.clone().sub(o);
      const t = w.dot(d);
      const closest = o.clone().addScaledVector(d, t);
      const dist = closest.distanceTo(hl);
      if (dist < bestD) { bestD = dist; best = a; }
    }
    if (best) this._pickCb(best.name, h);
  }

  // ---------------------------------------------------------------- loop
  resize() {
    const r = this.canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (r.width < 2 || r.height < 2) return;
    this.renderer.setPixelRatio(dpr);
    this.renderer.setSize(r.width, r.height, false);
    this.camera.aspect = r.width / r.height;
    this.camera.updateProjectionMatrix();
  }

  _render(now) {
    const dt = Math.min(0.05, ((now - (this._prev || now)) / 1000) || 0.016);
    this._prev = now;
    this.controls.update();
    if (this.built) { this._applyPose(dt); this._animate(dt, this._lastFrame); }
    this.renderer.render(this.scene, this.camera);
    this._fpsN = (this._fpsN || 0) + 1;
    if (!this._fpsT) this._fpsT = now;
    if (now - this._fpsT >= 1000) { this.fps = this._fpsN; this._fpsN = 0; this._fpsT = now; }
    requestAnimationFrame(this._raf);
  }

  _disposeBody() {
    if (this.rig) this.body.remove(this.rig);
    this.bones = {}; this.internals = []; this.skinMeshes = []; this.skinMats = {};
    this.eyeL = this.eyeR = null; this.mouth = null; this._springs = {};
    this._woundMeshes = []; this._breathMeshes = [];
    this._dmgApplied = []; this._dmgKey = null; this._woundKey = null;
    this.woundMarkers.clear(); this.woundTracks.clear(); this.deviceMarkers.clear(); this.volumes.clear();
    this.built = false;
  }
}
