import { useEffect, useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import {
  Line,
  OrbitControls,
  OrthographicCamera,
  PerspectiveCamera,
} from "@react-three/drei";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";
import type {
  EvaluatorTransmissionEvent,
  ObserverTransmissionEvent,
  ScopedSimulationResponse,
} from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import { type PositionedNode, type RenderedEdge } from "../../utils/topologyLayout";

export type HoverTarget =
  | { kind: "node"; node: PositionedNode }
  | { kind: "edge"; edge: RenderedEdge; p1: PositionedNode; p2: PositionedNode }
  | null;

interface MeshSceneProps {
  data: ScopedSimulationResponse;
  nodes: PositionedNode[];
  edges: RenderedEdge[];
  timelineMax: number;
  hoveredKey: string | null;
  onHoverChange: (target: HoverTarget) => void;
  labelElementsRef: React.MutableRefObject<Map<number, HTMLDivElement>>;
}

const EDGE_COLORS: Record<RenderedEdge["kind"], string> = {
  inferred: "#4C78D4",
  truth: "#94A3B8",
  tp: "#168B83",
  fp: "#D34C55",
  fn: "#C58A35",
};

function nodeColor(
  node: PositionedNode,
  isObserver: boolean,
  isActiveSender: boolean,
  simTime: number,
): string {
  if (isObserver) {
    return isActiveSender ? "#356AE6" : "#64748B";
  }
  const ev = node.rawEvaluator;
  if (!ev) return "#64748B";
  if (ev.id === 0) return "#168B83";
  const reached =
    ev.delivered && (ev.delivery_time === null || simTime >= ev.delivery_time - 1e-6);
  if (reached && ev.tx_count > 0) return "#356AE6";
  if (reached) return "#2A6F97";
  return "#94A3B8";
}

function ClickableEdge({
  edge,
  p1,
  p2,
  selected,
  hovered,
  onSelect,
  onHover,
}: {
  edge: RenderedEdge;
  p1: PositionedNode;
  p2: PositionedNode;
  selected: boolean;
  hovered: boolean;
  onSelect: () => void;
  onHover: (isOver: boolean) => void;
}) {
  const hitbox = useMemo(() => {
    const start = new THREE.Vector3(p1.wx, p1.wy, p1.wz);
    const end = new THREE.Vector3(p2.wx, p2.wy, p2.wz);
    const mid = start.clone().add(end).multiplyScalar(0.5);
    const dir = end.clone().sub(start);
    const len = dir.length();
    const quat = new THREE.Quaternion().setFromUnitVectors(
      new THREE.Vector3(0, 1, 0),
      len > 1e-5 ? dir.normalize() : new THREE.Vector3(0, 1, 0),
    );
    return { mid, len, quat };
  }, [p1.wx, p1.wy, p1.wz, p2.wx, p2.wy, p2.wz]);

  const color = selected ? "#C58A35" : hovered ? "#172033" : EDGE_COLORS[edge.kind];
  const dashed = (edge.kind === "fp" || edge.kind === "fn") && !selected;

  return (
    <group>
      <Line
        points={[
          [p1.wx, p1.wy, p1.wz],
          [p2.wx, p2.wy, p2.wz],
        ]}
        color={color}
        lineWidth={
          selected ? 3.2 : hovered ? 2.6 : edge.kind === "truth" || edge.kind === "fn" ? 1.3 : 1.75
        }
        dashed={dashed}
        dashSize={0.24}
        gapSize={0.14}
        transparent
        opacity={
          selected || hovered ? 1 : edge.kind === "truth" ? 0.62 : edge.kind === "fn" ? 0.78 : 0.85
        }
      />

      {selected && (
        <>
          <mesh position={[p1.wx, p1.wy + 0.01, p1.wz]} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.25, 0.31, 24]} />
            <meshBasicMaterial color="#C58A35" side={THREE.DoubleSide} />
          </mesh>
          <mesh position={[p2.wx, p2.wy + 0.01, p2.wz]} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.25, 0.31, 24]} />
            <meshBasicMaterial color="#C58A35" side={THREE.DoubleSide} />
          </mesh>
        </>
      )}

      <mesh
        position={hitbox.mid}
        quaternion={hitbox.quat}
        onClick={(e) => {
          e.stopPropagation();
          onSelect();
        }}
        onPointerOver={(e) => {
          e.stopPropagation();
          document.body.style.cursor = "pointer";
          onHover(true);
        }}
        onPointerOut={(e) => {
          e.stopPropagation();
          document.body.style.cursor = "auto";
          onHover(false);
        }}
      >
        <cylinderGeometry args={[0.14, 0.14, Math.max(0.05, hitbox.len), 6]} />
        <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>
    </group>
  );
}

function LabelProjector({
  nodes,
  showLabels,
  isObserver,
  selectedNodeId,
  selectedEdge,
  hoveredKey,
  activeSenders,
  labelElementsRef,
}: {
  nodes: PositionedNode[];
  showLabels: boolean;
  isObserver: boolean;
  selectedNodeId: number | null;
  selectedEdge: [number, number] | null;
  hoveredKey: string | null;
  activeSenders: Set<number>;
  labelElementsRef: React.MutableRefObject<Map<number, HTMLDivElement>>;
}) {
  const { camera, size } = useThree();
  const vecRef = useRef(new THREE.Vector3());

  useFrame(() => {
    const v = vecRef.current;
    const placed: { x1: number; y1: number; x2: number; y2: number }[] = [];

    for (const n of nodes) {
      const el = labelElementsRef.current.get(n.key);
      if (!el) continue;

      const isSelected = selectedEdge === null && n.key === selectedNodeId;
      const isHovered = hoveredKey === `node:${n.key}`;
      const isActive = activeSenders.has(n.key);
      const mustShow = isSelected || isHovered || isActive || (!isObserver && n.key === 0);
      if (!showLabels || (nodes.length > 28 && !mustShow)) {
        el.style.display = "none";
        continue;
      }

      const radius = !isObserver && n.rawEvaluator?.id === 0 ? 0.25 : 0.2;
      v.set(n.wx, n.wy + radius + 0.16, n.wz);
      v.project(camera);

      if (v.z > 1 || v.z < -1) {
        el.style.display = "none";
        continue;
      }

      const sx = (v.x * 0.5 + 0.5) * size.width;
      const sy = (-v.y * 0.5 + 0.5) * size.height;

      // Keep clear of top floating toolbar, bottom legend, and bottom-left minimap
      const inMinimapZone = sx < 170 && sy > size.height - 135;
      if (sx < 24 || sx > size.width - 24 || sy < 48 || sy > size.height - 52 || inMinimapZone) {
        el.style.display = "none";
        continue;
      }

      const box = { x1: sx - 22, y1: sy - 9, x2: sx + 22, y2: sy + 9 };
      const collides =
        !mustShow &&
        placed.some(
          (b) => box.x1 < b.x2 && box.x2 > b.x1 && box.y1 < b.y2 && box.y2 > b.y1,
        );
      if (collides) {
        el.style.display = "none";
        continue;
      }

      placed.push(box);
      el.style.display = "block";
      el.style.transform = `translate3d(${sx.toFixed(1)}px, ${sy.toFixed(1)}px, 0) translate(-50%, -100%)`;
    }
  });

  return null;
}

function PlaybackTicker({ timelineMax }: { timelineMax: number }) {
  const advanceSimTime = useWorkbenchStore((s) => s.advanceSimTime);
  useFrame((_, delta) => {
    const dt = Math.min(0.1, delta);
    advanceSimTime(dt, timelineMax);
  });
  return null;
}

function CameraController({
  projection,
  controlsRef,
}: {
  projection: "2d" | "2.5d" | "3d";
  controlsRef: React.RefObject<OrbitControlsImpl | null>;
}) {
  const { camera } = useThree();
  const cameraCommand = useWorkbenchStore((s) => s.cameraCommand);
  const lastSeqRef = useRef(0);

  useEffect(() => {
    const ctrl = controlsRef.current;
    if (projection === "2d") {
      camera.position.set(0, 22, 0.001);
      if (camera instanceof THREE.OrthographicCamera) {
        camera.zoom = 62;
        camera.updateProjectionMatrix();
      }
    } else if (projection === "2.5d") {
      camera.position.set(10.5, 9.8, 10.5);
      if (camera instanceof THREE.OrthographicCamera) {
        camera.zoom = 60;
        camera.updateProjectionMatrix();
      }
    } else {
      camera.position.set(8.8, 7.6, 9.2);
    }
    if (ctrl) {
      ctrl.target.set(0, 0.35, 0);
      ctrl.update();
    }
  }, [projection, camera, controlsRef]);

  useEffect(() => {
    if (cameraCommand.seq === lastSeqRef.current) return;
    lastSeqRef.current = cameraCommand.seq;
    const ctrl = controlsRef.current;
    if (cameraCommand.action === "reset") {
      if (projection === "2d") {
        camera.position.set(0, 22, 0.001);
      } else if (projection === "2.5d") {
        camera.position.set(10.5, 9.8, 10.5);
      } else {
        camera.position.set(8.8, 7.6, 9.2);
      }
      if (camera instanceof THREE.OrthographicCamera) {
        camera.zoom = projection === "2d" ? 62 : 60;
        camera.updateProjectionMatrix();
      }
      if (ctrl) {
        ctrl.target.set(0, 0.35, 0);
        ctrl.update();
      }
      return;
    }

    const factor = cameraCommand.action === "zoom_in" ? 1.2 : 1 / 1.2;
    if (camera instanceof THREE.OrthographicCamera) {
      camera.zoom = Math.max(24, Math.min(200, camera.zoom * factor));
      camera.updateProjectionMatrix();
    } else {
      const target = ctrl ? ctrl.target : new THREE.Vector3(0, 0.45, 0);
      const offset = camera.position.clone().sub(target);
      offset.multiplyScalar(cameraCommand.action === "zoom_in" ? 0.82 : 1.22);
      if (offset.length() >= 3 && offset.length() <= 40) {
        camera.position.copy(target).add(offset);
      }
    }
  }, [cameraCommand, projection, camera, controlsRef]);

  return null;
}

export function MeshScene({
  data,
  nodes,
  edges,
  timelineMax,
  hoveredKey,
  onHoverChange,
  labelElementsRef,
}: MeshSceneProps) {
  const projection = useWorkbenchStore((s) => s.projection);
  const layers = useWorkbenchStore((s) => s.layers);
  const simTime = useWorkbenchStore((s) => s.simTime);
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
  const selectNode = useWorkbenchStore((s) => s.selectNode);
  const selectEdge = useWorkbenchStore((s) => s.selectEdge);
  const controlsRef = useRef<OrbitControlsImpl | null>(null);

  const isObserver = data.perspective === "observer";

  const nodeMap = useMemo(() => {
    const map = new Map<number, PositionedNode>();
    for (const n of nodes) map.set(n.key, n);
    return map;
  }, [nodes]);

  const activeActivity = useMemo(() => {
    const activeSenders = new Set<number>();
    const pulseEvents: { key: string; node: PositionedNode; progress: number }[] = [];
    const hopCapsules: {
      key: string;
      pos: [number, number, number];
      from: PositionedNode;
      to: PositionedNode;
    }[] = [];

    if (isObserver) {
      const seenStamps = new Set<string>();
      for (const tx of data.transmissions as ObserverTransmissionEvent[]) {
        const elapsed = simTime - tx.time;
        if (elapsed < 0 || elapsed > 0.9) continue;
        activeSenders.add(tx.sender_slot);
        const stamp = `${tx.sender_slot}-${tx.time.toFixed(4)}`;
        if (seenStamps.has(stamp)) continue;
        seenStamps.add(stamp);
        const sp = nodeMap.get(tx.sender_slot);
        if (sp) {
          pulseEvents.push({ key: stamp, node: sp, progress: elapsed / 0.9 });
        }
      }
    } else {
      for (const tx of data.transmissions as EvaluatorTransmissionEvent[]) {
        const end =
          tx.delivery_time !== null && tx.delivery_time > tx.time + 0.05
            ? Math.min(tx.delivery_time, tx.time + Math.max(0.2, data.config.transmission_delay) * 1.35)
            : tx.time + Math.max(0.25, data.config.transmission_delay * 0.85);
        if (simTime < tx.time - 1e-6 || simTime > end + 1e-6) continue;
        activeSenders.add(tx.sender);
        const sp = nodeMap.get(tx.sender);
        const rp = nodeMap.get(tx.receiver);
        if (!sp || !rp) continue;
        const prog = Math.min(1, Math.max(0, (simTime - tx.time) / Math.max(0.05, end - tx.time)));
        hopCapsules.push({
          key: `hop-${tx.event_idx}`,
          pos: [
            sp.wx + (rp.wx - sp.wx) * prog,
            sp.wy + (rp.wy - sp.wy) * prog,
            sp.wz + (rp.wz - sp.wz) * prog,
          ],
          from: sp,
          to: rp,
        });
      }
    }
    return { activeSenders, pulseEvents, hopCapsules };
  }, [data.transmissions, data.config.transmission_delay, isObserver, nodeMap, simTime]);

  const selectedEdgeKey = selectedEdge
    ? `${Math.min(selectedEdge[0], selectedEdge[1])}-${Math.max(selectedEdge[0], selectedEdge[1])}`
    : null;

  return (
    <>
      <color attach="background" args={["#F4F7FB"]} />
      <ambientLight intensity={0.95} />
      <directionalLight position={[8, 16, 10]} intensity={1.1} color="#FFFFFF" />
      <directionalLight position={[-8, 6, -10]} intensity={0.45} color="#DCE6F4" />

      {projection !== "3d" ? (
        <OrthographicCamera makeDefault near={-50} far={100} zoom={60} position={[10.5, 9.8, 10.5]} />
      ) : (
        <PerspectiveCamera makeDefault fov={40} near={0.1} far={150} position={[8.8, 7.6, 9.2]} />
      )}

      <OrbitControls
        key={projection}
        ref={controlsRef}
        makeDefault
        enableRotate={projection === "3d"}
        enablePan
        enableZoom
        minDistance={3}
        maxDistance={40}
      />

      <CameraController projection={projection} controlsRef={controlsRef} />
      <PlaybackTicker timelineMax={timelineMax} />
      <LabelProjector
        nodes={nodes}
        showLabels={layers.labels}
        isObserver={isObserver}
        selectedNodeId={selectedNodeId}
        selectedEdge={selectedEdge}
        hoveredKey={hoveredKey}
        activeSenders={activeActivity.activeSenders}
        labelElementsRef={labelElementsRef}
      />

      {layers.grid && (
        <gridHelper args={[11, 11, "#CBD5E1", "#E2E8F0"]} position={[0, 0, 0]} />
      )}

      {layers.grid &&
        projection !== "2d" &&
        nodes.map((n) =>
          n.wy > 0.02 ? (
            <Line
              key={`stem-${n.key}`}
              points={[
                [n.wx, 0, n.wz],
                [n.wx, n.wy, n.wz],
              ]}
              color={selectedEdge === null && n.key === selectedNodeId ? "#C58A35" : "#CBD5E1"}
              lineWidth={selectedEdge === null && n.key === selectedNodeId ? 1.8 : 1}
              transparent
              opacity={0.85}
            />
          ) : null,
        )}

      {layers.links &&
        edges.map((edge) => {
          const p1 = nodeMap.get(edge.u);
          const p2 = nodeMap.get(edge.v);
          if (!p1 || !p2) return null;
          return (
            <ClickableEdge
              key={edge.key}
              edge={edge}
              p1={p1}
              p2={p2}
              selected={edge.key === selectedEdgeKey}
              hovered={hoveredKey === `edge:${edge.key}`}
              onSelect={() => selectEdge([edge.u, edge.v])}
              onHover={(over) =>
                onHoverChange(over ? { kind: "edge", edge, p1, p2 } : null)
              }
            />
          );
        })}

      {layers.activity &&
        isObserver &&
        activeActivity.pulseEvents.map((p) => (
          <mesh
            key={`pulse-${p.key}`}
            position={[p.node.wx, p.node.wy + 0.01, p.node.wz]}
            rotation={[-Math.PI / 2, 0, 0]}
          >
            <ringGeometry args={[0.28 + p.progress * 1.0, 0.33 + p.progress * 1.0, 32]} />
            <meshBasicMaterial
              color="#356AE6"
              transparent
              opacity={Math.max(0, (1 - p.progress) * 0.85)}
              side={THREE.DoubleSide}
            />
          </mesh>
        ))}

      {layers.activity &&
        !isObserver &&
        activeActivity.hopCapsules.map((h) => (
          <group key={h.key}>
            <Line
              points={[
                [h.from.wx, h.from.wy, h.from.wz],
                [h.to.wx, h.to.wy, h.to.wz],
              ]}
              color="#356AE6"
              lineWidth={2.2}
              transparent
              opacity={0.8}
            />
            <mesh position={h.pos}>
              <sphereGeometry args={[0.11, 12, 12]} />
              <meshStandardMaterial color="#C58A35" roughness={0.35} metalness={0.1} />
            </mesh>
          </group>
        ))}

      {nodes.map((n) => {
        const isSelected = selectedEdge === null && n.key === selectedNodeId;
        const isHovered = hoveredKey === `node:${n.key}`;
        const isActiveSender = activeActivity.activeSenders.has(n.key);
        const radius = !isObserver && n.rawEvaluator?.id === 0 ? 0.25 : 0.2;
        const color = nodeColor(n, isObserver, isActiveSender, simTime);

        return (
          <group key={`node-${n.key}`} position={[n.wx, n.wy, n.wz]}>
            <mesh
              onClick={(e) => {
                e.stopPropagation();
                selectNode(n.key);
              }}
              onPointerOver={(e) => {
                e.stopPropagation();
                document.body.style.cursor = "pointer";
                onHoverChange({ kind: "node", node: n });
              }}
              onPointerOut={(e) => {
                e.stopPropagation();
                document.body.style.cursor = "auto";
                onHoverChange(null);
              }}
            >
              <sphereGeometry args={[radius, 22, 22]} />
              <meshStandardMaterial
                color={isSelected ? "#C58A35" : isHovered ? "#1E4AB8" : color}
                roughness={0.42}
                metalness={0.12}
              />
            </mesh>

            {(isSelected || isHovered) && (
              <mesh rotation={[-Math.PI / 2, 0, 0]}>
                <ringGeometry args={[radius + 0.06, radius + 0.115, 24]} />
                <meshBasicMaterial
                  color={isSelected ? "#C58A35" : "#356AE6"}
                  side={THREE.DoubleSide}
                />
              </mesh>
            )}
          </group>
        );
      })}
    </>
  );
}
