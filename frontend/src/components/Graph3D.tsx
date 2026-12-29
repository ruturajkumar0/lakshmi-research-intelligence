import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RotateCcw } from "lucide-react";

export interface Graph3DNode {
  id: string;
  label: string;
  group: "target" | "citing" | "reference" | "author" | "keyword";
  weight?: number;
  meta?: string;
}

export interface Graph3DEdge {
  source: string;
  target: string;
  weight?: number;
}

interface Graph3DProps {
  nodes: Graph3DNode[];
  edges: Graph3DEdge[];
  height?: number;
  dark?: boolean;
  onNodeClick?: (node: Graph3DNode) => void;
}

const GROUP_COLORS: Record<Graph3DNode["group"], number> = {
  target: 0x1d63dc,
  citing: 0x0d9488,
  reference: 0xf59e0b,
  author: 0x6366f1,
  keyword: 0x10b981,
};

export function Graph3D({ nodes, edges, height = 340, dark = false, onNodeClick }: Graph3DProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const [hovered, setHovered] = useState<Graph3DNode | null>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container || nodes.length === 0) return;

    const width = container.clientWidth || 600;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(dark ? 0x020617 : 0xf8fafc);

    const camera = new THREE.PerspectiveCamera(50, width / height, 0.1, 2000);
    camera.position.set(0, 40, 175);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controlsRef.current = controls;

    // Lighting
    scene.add(new THREE.AmbientLight(0xffffff, 0.8));
    const dirLight = new THREE.DirectionalLight(0xffffff, 0.9);
    dirLight.position.set(60, 100, 80);
    scene.add(dirLight);

    // Deterministic 3D force layout
    const posMap = new Map<string, THREE.Vector3>();
    const velMap = new Map<string, THREE.Vector3>();
    nodes.forEach((n, idx) => {
      if (n.group === "target") {
        posMap.set(n.id, new THREE.Vector3(0, 0, 0));
      } else {
        const phi = Math.acos(1 - (2 * (idx + 0.5)) / Math.max(nodes.length, 1));
        const theta = Math.PI * (1 + Math.sqrt(5)) * idx;
        const r = n.group === "citing" ? 55 : n.group === "reference" ? 72 : 60;
        posMap.set(
          n.id,
          new THREE.Vector3(r * Math.sin(phi) * Math.cos(theta), r * Math.sin(phi) * Math.sin(theta), r * Math.cos(phi))
        );
      }
      velMap.set(n.id, new THREE.Vector3());
    });

    for (let iter = 0; iter < 50; iter++) {
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const p1 = posMap.get(nodes[i].id)!;
          const p2 = posMap.get(nodes[j].id)!;
          const diff = new THREE.Vector3().subVectors(p1, p2);
          const dist = Math.max(diff.length(), 1);
          const repulse = 420 / (dist * dist);
          diff.normalize().multiplyScalar(repulse);
          if (nodes[i].group !== "target") velMap.get(nodes[i].id)!.add(diff);
          if (nodes[j].group !== "target") velMap.get(nodes[j].id)!.sub(diff);
        }
      }
      for (const e of edges) {
        const p1 = posMap.get(e.source);
        const p2 = posMap.get(e.target);
        if (!p1 || !p2) continue;
        const diff = new THREE.Vector3().subVectors(p2, p1);
        const dist = diff.length();
        const attract = (dist - 48) * 0.04;
        diff.normalize().multiplyScalar(attract);
        velMap.get(e.source)?.add(diff);
        velMap.get(e.target)?.sub(diff);
      }
      for (const n of nodes) {
        if (n.group === "target") continue;
        const v = velMap.get(n.id)!;
        posMap.get(n.id)!.add(v);
        v.multiplyScalar(0.65);
      }
    }

    // Draw edges
    const linePositions: number[] = [];
    for (const e of edges) {
      const p1 = posMap.get(e.source);
      const p2 = posMap.get(e.target);
      if (p1 && p2) {
        linePositions.push(p1.x, p1.y, p1.z, p2.x, p2.y, p2.z);
      }
    }
    if (linePositions.length > 0) {
      const lineGeo = new THREE.BufferGeometry();
      lineGeo.setAttribute("position", new THREE.Float32BufferAttribute(linePositions, 3));
      const lineMat = new THREE.LineBasicMaterial({
        color: dark ? 0x475569 : 0x94a3b8,
        transparent: true,
        opacity: 0.45,
      });
      scene.add(new THREE.LineSegments(lineGeo, lineMat));
    }

    // Draw nodes
    const meshes: THREE.Mesh[] = [];
    const sphereGeo = new THREE.SphereGeometry(1, 20, 20);
    for (const n of nodes) {
      const radius = n.group === "target" ? 6.5 : Math.min(5.2, Math.max(2.4, Math.log10((n.weight || 1) + 10) * 1.9));
      const mat = new THREE.MeshStandardMaterial({
        color: GROUP_COLORS[n.group] ?? 0x1d63dc,
        roughness: 0.35,
        metalness: 0.1,
      });
      const mesh = new THREE.Mesh(sphereGeo, mat);
      mesh.scale.setScalar(radius);
      mesh.position.copy(posMap.get(n.id)!);
      mesh.userData = { node: n };
      scene.add(mesh);
      meshes.push(mesh);
    }

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();

    const onPointerMove = (ev: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(meshes);
      if (hits.length > 0) {
        setHovered(hits[0].object.userData.node as Graph3DNode);
        renderer.domElement.style.cursor = "pointer";
      } else {
        setHovered(null);
        renderer.domElement.style.cursor = "grab";
      }
    };

    const onClick = (ev: MouseEvent) => {
      if (!onNodeClick) return;
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(meshes);
      if (hits.length > 0) {
        onNodeClick(hits[0].object.userData.node as Graph3DNode);
      }
    };

    renderer.domElement.addEventListener("pointermove", onPointerMove);
    renderer.domElement.addEventListener("click", onClick);

    let frameId = 0;
    const animate = () => {
      frameId = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const ro = new ResizeObserver(() => {
      if (!container) return;
      const w = container.clientWidth || 600;
      camera.aspect = w / height;
      camera.updateProjectionMatrix();
      renderer.setSize(w, height);
    });
    ro.observe(container);

    return () => {
      cancelAnimationFrame(frameId);
      ro.disconnect();
      renderer.domElement.removeEventListener("pointermove", onPointerMove);
      renderer.domElement.removeEventListener("click", onClick);
      controls.dispose();
      renderer.dispose();
    };
  }, [nodes, edges, height, dark]);

  const resetCamera = () => {
    if (cameraRef.current && controlsRef.current) {
      cameraRef.current.position.set(0, 40, 175);
      controlsRef.current.target.set(0, 0, 0);
      controlsRef.current.update();
    }
  };

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-200 dark:border-slate-800">
      <div ref={mountRef} style={{ height: `${height}px`, width: "100%" }} />
      <button
        type="button"
        onClick={resetCamera}
        className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-lg bg-white/90 px-2.5 py-1 text-xs font-medium text-slate-700 shadow-sm hover:bg-white dark:bg-slate-900/90 dark:text-slate-200"
      >
        <RotateCcw className="h-3 w-3" /> Reset 3D
      </button>
      {hovered && (
        <div className="pointer-events-none absolute bottom-3 left-3 max-w-sm rounded-lg bg-slate-900/90 px-3 py-2 text-xs text-white shadow-lg">
          <div className="font-semibold">{hovered.label}</div>
          <div className="text-[11px] text-slate-300">
            {hovered.group.toUpperCase()}
            {hovered.meta ? ` · ${hovered.meta}` : ""}
          </div>
        </div>
      )}
    </div>
  );
}
