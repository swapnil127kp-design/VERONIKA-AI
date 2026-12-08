/**
 * VERONIKA Living Neural Galaxy — 3D Three.js + 2D Canvas Fallback Runtime
 * Renders real graph nodes & relationships from /api/galaxy/snapshot and
 * animates real backend activity pulses over WebSocket.
 */
(function () {
  "use strict";

  const THEMES = {
    DEFAULT: { primary: 0xffaa30, secondary: 0x00d2ff, css: "#ffaa30", css2: "#00d2ff" },
    FRIDAY: { primary: 0x00d2ff, secondary: 0x60a5fa, css: "#00d2ff", css2: "#60a5fa" },
    GIRLFRIEND: { primary: 0xff007f, secondary: 0xc084fc, css: "#ff007f", css2: "#c084fc" },
    COMPANION: { primary: 0xff007f, secondary: 0xc084fc, css: "#ff007f", css2: "#c084fc" },
    ULTRON: { primary: 0xff1a1a, secondary: 0xff6b35, css: "#ff1a1a", css2: "#ff6b35" },
  };

  const TYPE_COLORS = {
    PROJECT: 0xffaa30,
    FILE: 0x38bdf8,
    TASK: 0x22c55e,
    AUTOMATION: 0xf59e0b,
    AGENT: 0xa855f7,
    MODEL: 0x00d2ff,
    BUSINESS: 0xf472b6,
    MEMORY: 0x2dd4bf,
    DEVICE: 0xfacc15,
  };

  let snapshot = { nodes: [], edges: [], clusters: [], stats: {} };
  let selectedNode = null;
  let hoveredNode = null;
  let use2D = false;
  let reducedMotion = false;
  let audioEnergy = 0.0;
  let currentTheme = THEMES.DEFAULT;

  // Three.js scene state
  let scene, camera, renderer, nodeGroup, edgeGroup, particleGroup, coreMesh;
  const nodeMeshes = new Map();
  const activePulses = [];
  let camTheta = 0.5, camPhi = 1.2, camRadius = 75;
  let isDraggingCam = false, dragNode = null, lastMouse = { x: 0, y: 0 };

  const stage3d = document.getElementById("stage-3d");
  const stage2d = document.getElementById("stage-2d");
  const pillState = document.getElementById("pill-state");
  const pillMode = document.getElementById("pill-mode");
  const pillWs = document.getElementById("pill-ws");
  const detailBox = document.getElementById("hud-details");
  const detailTitle = document.getElementById("detail-title");
  const detailBody = document.getElementById("detail-body");
  const timelineList = document.getElementById("timeline-list");
  const contextMenu = document.getElementById("context-menu");

  function applyTheme(modeName) {
    const key = (modeName || "DEFAULT").toUpperCase();
    currentTheme = THEMES[key] || THEMES.DEFAULT;
    document.documentElement.style.setProperty("--accent", currentTheme.css);
    document.documentElement.style.setProperty("--accent2", currentTheme.css2);
    pillMode.textContent = `MODE: ${key}`;
    if (coreMesh && coreMesh.material) {
      coreMesh.material.color.setHex(currentTheme.primary);
    }
  }

  function init3D() {
    if (!window.THREE) {
      use2D = true;
      stage3d.style.display = "none";
      stage2d.style.display = "block";
      return;
    }
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.1, 800);
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    stage3d.appendChild(renderer.domElement);

    nodeGroup = new THREE.Group();
    edgeGroup = new THREE.Group();
    particleGroup = new THREE.Group();
    scene.add(edgeGroup, nodeGroup, particleGroup);

    // Central luminous neural core + wireframe shell
    const coreGeo = new THREE.SphereGeometry(3.2, 24, 24);
    const coreMat = new THREE.MeshBasicMaterial({ color: currentTheme.primary, wireframe: true, transparent: true, opacity: 0.65 });
    coreMesh = new THREE.Mesh(coreGeo, coreMat);
    scene.add(coreMesh);

    const haloGeo = new THREE.SphereGeometry(52, 20, 20);
    const haloMat = new THREE.MeshBasicMaterial({ color: 0x00d2ff, wireframe: true, transparent: true, opacity: 0.05 });
    scene.add(new THREE.Mesh(haloGeo, haloMat));

    updateCamera();
  }

  function updateCamera() {
    if (!camera) return;
    camera.position.x = camRadius * Math.sin(camPhi) * Math.cos(camTheta);
    camera.position.y = camRadius * Math.cos(camPhi);
    camera.position.z = camRadius * Math.sin(camPhi) * Math.sin(camTheta);
    camera.lookAt(0, 0, 0);
  }

  function rebuildGraphMeshes() {
    if (!nodeGroup || !window.THREE) return;
    while (nodeGroup.children.length) nodeGroup.remove(nodeGroup.children[0]);
    while (edgeGroup.children.length) edgeGroup.remove(edgeGroup.children[0]);
    nodeMeshes.clear();

    const q = document.getElementById("search-box").value.trim().toLowerCase();
    const tFilter = document.getElementById("type-filter").value;

    const visibleNodes = (snapshot.nodes || []).filter((n) => {
      if (tFilter && n.type !== tFilter) return false;
      if (q && !`${n.label} ${n.cluster} ${n.summary}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const visibleIds = new Set(visibleNodes.map((n) => n.node_id));

    for (const n of visibleNodes) {
      const color = TYPE_COLORS[n.type] || 0x94a3b8;
      const radius = n.type === "PROJECT" ? 1.5 : n.type === "AGENT" ? 1.25 : 0.9;
      const geo = new THREE.SphereGeometry(radius, 14, 14);
      const mat = new THREE.MeshBasicMaterial({ color });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(n.x || 0, n.y || 0, n.z || 0);
      mesh.userData = { node: n, vx: 0, vy: 0 };
      nodeGroup.add(mesh);
      nodeMeshes.set(n.node_id, mesh);
    }

    for (const e of snapshot.edges || []) {
      if (!visibleIds.has(e.source) || !visibleIds.has(e.target)) continue;
      const a = nodeMeshes.get(e.source);
      const b = nodeMeshes.get(e.target);
      if (!a || !b) continue;
      const pts = [a.position.clone(), b.position.clone()];
      const geo = new THREE.BufferGeometry().setFromPoints(pts);
      const mat = new THREE.LineBasicMaterial({ color: currentTheme.secondary, transparent: true, opacity: 0.3 });
      edgeGroup.add(new THREE.Line(geo, mat));
    }
  }

  function spawnPulse(sourceId, targetId) {
    if (reducedMotion || !window.THREE) return;
    const a = nodeMeshes.get(sourceId);
    const b = nodeMeshes.get(targetId);
    if (!a || !b) return;
    const mesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.45, 8, 8),
      new THREE.MeshBasicMaterial({ color: 0xffffff })
    );
    particleGroup.add(mesh);
    activePulses.push({ mesh, from: a.position.clone(), to: b.position.clone(), t: 0 });
  }

  function showDetails(node) {
    if (!node) return;
    selectedNode = node;
    detailBox.style.display = "block";
    detailTitle.textContent = `${node.type}: ${node.label}`;
    detailBody.innerHTML = `
      <div><b>ID:</b> <span class="muted">${node.node_id}</span></div>
      <div><b>Cluster:</b> ${node.cluster}</div>
      <div><b>Status:</b> ${node.status}</div>
      <div><b>Source:</b> <span class="muted">${node.source_ref || "N/A"}</span></div>
      <div style="margin-top:6px;">${node.summary || "No summary recorded."}</div>
    `;
  }

  function arrangeGrid() {
    const list = Array.from(nodeMeshes.values());
    const cols = Math.max(1, Math.ceil(Math.sqrt(list.length)));
    list.forEach((mesh, idx) => {
      const r = Math.floor(idx / cols);
      const c = idx % cols;
      mesh.position.set((c - cols / 2) * 5, (cols / 2 - r) * 5, 0);
    });
  }

  async function fetchSnapshot() {
    try {
      const res = await fetch("/api/galaxy/snapshot");
      if (res.ok) {
        snapshot = await res.json();
        rebuildGraphMeshes();
      }
      const actRes = await fetch("/api/galaxy/activity");
      if (actRes.ok) {
        const data = await actRes.json();
        renderTimeline(data.events || []);
      }
    } catch (err) {
      console.warn("Galaxy snapshot load failed:", err);
    }
  }

  function renderTimeline(events) {
    if (!events.length) {
      timelineList.innerHTML = '<div class="muted">No activity events yet.</div>';
      return;
    }
    timelineList.innerHTML = events
      .slice(0, 12)
      .map((e) => `<div class="event-row"><span class="event-stage">${e.stage}</span> · ${e.summary}</div>`)
      .join("");
  }

  function connectWS() {
    const port = window.__VERONIKA_WS_PORT__ && !window.__VERONIKA_WS_PORT__.includes("__")
      ? window.__VERONIKA_WS_PORT__
      : "8766";
    const ws = new WebSocket(`ws://127.0.0.1:${port}/orb`);
    ws.onopen = () => {
      pillWs.textContent = "WS: CONNECTED";
      pillWs.classList.remove("warn");
      pillWs.classList.add("live");
    };
    ws.onclose = () => {
      pillWs.textContent = "WS: DISCONNECTED";
      pillWs.classList.add("warn");
      pillWs.classList.remove("live");
      setTimeout(connectWS, 2500);
    };
    ws.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data);
        if (data.type === "state" || data.type === "assistant.state") {
          pillState.textContent = `STATE: ${data.value}`;
        } else if (data.type === "mode") {
          applyTheme(data.value);
        } else if (data.type === "audio") {
          audioEnergy = Number(data.value) || 0;
        } else if (data.type === "galaxy.activity" && data.event) {
          if (data.event.source_node_id && data.event.target_node_id) {
            spawnPulse(data.event.source_node_id, data.event.target_node_id);
          }
          fetchSnapshot();
        }
      } catch (_) {}
    };
  }

  function draw2D() {
    const ctx = stage2d.getContext("2d");
    stage2d.width = window.innerWidth;
    stage2d.height = window.innerHeight;
    ctx.clearRect(0, 0, stage2d.width, stage2d.height);
    const cx = stage2d.width / 2;
    const cy = stage2d.height / 2;
    const scale = Math.max(4, Math.min(10, 420 / Math.max(10, camRadius)));

    ctx.strokeStyle = "rgba(0,210,255,0.22)";
    for (const e of snapshot.edges || []) {
      const a = (snapshot.nodes || []).find((n) => n.node_id === e.source);
      const b = (snapshot.nodes || []).find((n) => n.node_id === e.target);
      if (!a || !b) continue;
      ctx.beginPath();
      ctx.moveTo(cx + (a.x || 0) * scale, cy + (a.y || 0) * scale);
      ctx.lineTo(cx + (b.x || 0) * scale, cy + (b.y || 0) * scale);
      ctx.stroke();
    }

    for (const n of snapshot.nodes || []) {
      const x = cx + (n.x || 0) * scale;
      const y = cy + (n.y || 0) * scale;
      ctx.fillStyle = `#${(TYPE_COLORS[n.type] || 0x94a3b8).toString(16).padStart(6, "0")}`;
      ctx.beginPath();
      ctx.arc(x, y, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#dbeafe";
      ctx.font = "10px Segoe UI";
      ctx.fillText(n.label.slice(0, 18), x + 8, y + 3);
    }
  }

  function animate() {
    requestAnimationFrame(animate);
    if (use2D) {
      draw2D();
      return;
    }
    if (!renderer || !scene || !camera) return;

    if (!reducedMotion) {
      if (coreMesh) {
        coreMesh.rotation.y += 0.004 + audioEnergy * 0.02;
        const s = 1 + audioEnergy * 0.35;
        coreMesh.scale.set(s, s, s);
      }
      for (let i = activePulses.length - 1; i >= 0; i--) {
        const p = activePulses[i];
        p.t += 0.025;
        p.mesh.position.lerpVectors(p.from, p.to, Math.min(1, p.t));
        if (p.t >= 1) {
          particleGroup.remove(p.mesh);
          activePulses.splice(i, 1);
        }
      }
      // Flick inertia with bounds
      nodeMeshes.forEach((m) => {
        if (m.userData.vx || m.userData.vy) {
          m.position.x += m.userData.vx;
          m.position.y += m.userData.vy;
          m.userData.vx *= 0.92;
          m.userData.vy *= 0.92;
          if (Math.abs(m.position.x) > 55) m.userData.vx *= -0.7;
          if (Math.abs(m.position.y) > 45) m.userData.vy *= -0.7;
        }
      });
    }
    renderer.render(scene, camera);
  }

  // Mouse & keyboard interactions
  function pickNode(clientX, clientY) {
    if (!camera || !window.THREE) return null;
    const ray = new THREE.Raycaster();
    const mouse = new THREE.Vector2(
      (clientX / window.innerWidth) * 2 - 1,
      -(clientY / window.innerHeight) * 2 + 1
    );
    ray.setFromCamera(mouse, camera);
    const hits = ray.intersectObjects(Array.from(nodeMeshes.values()));
    return hits.length ? hits[0].object : null;
  }

  window.addEventListener("mousedown", (e) => {
    if (e.target.closest(".hud") || e.target.closest("#context-menu")) return;
    contextMenu.style.display = "none";
    lastMouse = { x: e.clientX, y: e.clientY };
    const hit = pickNode(e.clientX, e.clientY);
    if (hit) {
      dragNode = hit;
      showDetails(hit.userData.node);
    } else {
      isDraggingCam = true;
    }
  });

  window.addEventListener("mousemove", (e) => {
    const dx = e.clientX - lastMouse.x;
    const dy = e.clientY - lastMouse.y;
    lastMouse = { x: e.clientX, y: e.clientY };
    if (dragNode) {
      dragNode.position.x += dx * 0.1;
      dragNode.position.y -= dy * 0.1;
    } else if (isDraggingCam) {
      camTheta -= dx * 0.007;
      camPhi = Math.max(0.2, Math.min(Math.PI - 0.2, camPhi - dy * 0.007));
      updateCamera();
    } else {
      const hit = pickNode(e.clientX, e.clientY);
      hoveredNode = hit ? hit.userData.node : null;
      document.body.style.cursor = hoveredNode ? "pointer" : "default";
    }
  });

  window.addEventListener("mouseup", () => {
    isDraggingCam = false;
    dragNode = null;
  });

  window.addEventListener("dblclick", (e) => {
    if (e.target.closest(".hud")) return;
    const hit = pickNode(e.clientX, e.clientY);
    if (hit) showDetails(hit.userData.node);
  });

  window.addEventListener("contextmenu", (e) => {
    if (e.target.closest(".hud")) return;
    e.preventDefault();
    const hit = pickNode(e.clientX, e.clientY);
    if (hit) selectedNode = hit.userData.node;
    contextMenu.style.left = `${e.clientX}px`;
    contextMenu.style.top = `${e.clientY}px`;
    contextMenu.style.display = "block";
  });

  window.addEventListener("wheel", (e) => {
    if (e.target.closest(".hud")) return;
    camRadius = Math.max(15, Math.min(180, camRadius + e.deltaY * 0.05));
    updateCamera();
  });

  window.addEventListener("resize", () => {
    if (!camera || !renderer) return;
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });

  // UI bindings
  document.getElementById("btn-refresh").onclick = fetchSnapshot;
  document.getElementById("btn-reset").onclick = () => { camTheta = 0.5; camPhi = 1.2; camRadius = 75; updateCamera(); };
  document.getElementById("btn-close-detail").onclick = () => { detailBox.style.display = "none"; };
  document.getElementById("search-box").oninput = rebuildGraphMeshes;
  document.getElementById("type-filter").onchange = rebuildGraphMeshes;
  document.getElementById("btn-2d").onclick = (e) => {
    use2D = !use2D;
    e.target.classList.toggle("active", use2D);
    stage3d.style.display = use2D ? "none" : "block";
    stage2d.style.display = use2D ? "block" : "none";
  };
  document.getElementById("btn-reduced").onclick = (e) => {
    reducedMotion = !reducedMotion;
    e.target.classList.toggle("active", reducedMotion);
  };

  contextMenu.onclick = (e) => {
    const act = e.target.getAttribute("data-act");
    contextMenu.style.display = "none";
    if (act === "details" && selectedNode) showDetails(selectedNode);
    if (act === "grid") arrangeGrid();
    if (act === "reset") { camTheta = 0.5; camPhi = 1.2; camRadius = 75; updateCamera(); }
    if (act === "focus" && selectedNode) {
      const m = nodeMeshes.get(selectedNode.node_id);
      if (m) { camRadius = 35; updateCamera(); }
    }
  };

  // H.O.L.O Hands integration
  const holo = new window.HoloHandsController({
    video: document.getElementById("holo-video"),
    overlay: document.getElementById("holo-overlay"),
    preview: document.getElementById("holo-preview"),
    badge: document.getElementById("holo-cam-badge"),
    statusEl: document.getElementById("holo-status"),
    onGesture: (g) => {
      if (g.gesture === "PEACE_RESET") document.getElementById("btn-reset").click();
      if (g.gesture === "TWO_HAND_GRID") arrangeGrid();
      if (g.gesture === "DOUBLE_PINCH" && selectedNode) showDetails(selectedNode);
      if (g.gesture === "TWO_HAND_PINCH" && g.distance) {
        camRadius = Math.max(15, Math.min(180, 120 - g.distance * 80));
        updateCamera();
      }
    },
  });

  document.getElementById("btn-holo-toggle").onclick = async (e) => {
    if (holo.enabled) {
      holo.stopCamera();
      e.target.textContent = "Hands ON";
      e.target.classList.remove("active");
    } else {
      const ok = await holo.startCamera();
      if (ok) {
        e.target.textContent = "Hands OFF";
        e.target.classList.add("active");
      }
    }
  };
  document.getElementById("btn-holo-reset").onclick = () => document.getElementById("btn-reset").click();
  document.getElementById("btn-holo-effects").onclick = (e) => {
    holo.setEffects(!holo.effectsEnabled);
    e.target.textContent = holo.effectsEnabled ? "Effects ON" : "Effects OFF";
    e.target.classList.toggle("active", holo.effectsEnabled);
  };
  document.getElementById("btn-holo-debug").onclick = (e) => {
    holo.setDebug(!holo.debugMode);
    e.target.textContent = holo.debugMode ? "Debug ON" : "Debug OFF";
    e.target.classList.toggle("active", holo.debugMode);
  };
  document.getElementById("btn-holo-retry").onclick = () => holo.startCamera();
  document.getElementById("holo-brightness").oninput = (e) => holo.setBrightness(e.target.value);
  document.getElementById("holo-sensitivity").oninput = (e) => holo.setSensitivity(e.target.value);

  init3D();
  applyTheme("DEFAULT");
  fetchSnapshot();
  connectWS();
  animate();
})();
