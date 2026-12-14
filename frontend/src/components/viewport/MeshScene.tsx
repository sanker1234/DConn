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
import {
  canonicalEdgeKey,
  extractFirstArrivalPath,
  resolveActiveStepEvent,
  type JourneyFocusMode,
} from "../../utils/journeyFocus";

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
  inferred: "#64748B",
  truth: "#738296",
  tp: "#0F766E",
  fp: "#D34C55",
  fn: "#C58A35",
};

function nodeColor(
  node: PositionedNode,
  isObserver: boolean,
  isActiveSender: boolean,
  simTime: number,
  sourceId: number,
  destinationId: number | null,
): string {
  if (isObserver) {
    return isActiveSender ? "#0F766E" : "#475569";
  }
  const ev = node.rawEvaluator;
  if (!ev) return "#64748B";
  if (ev.id === sourceId) return "#0F766E";
  const reached =
    ev.delivered && (ev.delivery_time === null || simTime >= ev.delivery_time - 1e-6);
  if (destinationId !== null && ev.id === destinationId) {
    return reached ? "#0D9488" : "#4F46E5";
  }
  if (isActiveSender) return "#D97706";
  if (reached && ev.tx_count > 0) return "#2B4C7E";
  if (reached) return "#5B7699";
  return "#94A3B8";
}

function hasSegmentLength(
  p1: PositionedNode,
  p2: PositionedNode,
): boolean {
  return Math.hypot(p2.wx - p1.wx, p2.wy - p1.wy, p2.wz - p1.wz) > 1e-4;
}

function ClickableEdge({
  edge,
  p1,
  p2,
  selected,
  hovered,
  denseGraph,
  isFocusedPath,
  isStepActiveEdge,
  dimmed,
  onSelect,
  onHover,
}: {
  edge: RenderedEdge;
  p1: PositionedNode;
  p2: PositionedNode;
  selected: boolean;
  hovered: boolean;
  denseGraph: boolean;
  isFocusedPath: boolean;
  isStepActiveEdge: boolean;
  dimmed: boolean;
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

  const color = selected
    ? "#C58A35"
    : isStepActiveEdge
      ? "#D97706"
      : isFocusedPath && edge.kind !== "fp" && edge.kind !== "fn"
        ? "#0D9488"
        : hovered
          ? "#151B26"
          : dimmed
            ? "#CBD5E1"
            : EDGE_COLORS[edge.kind];
  const dashed = (edge.kind === "fp" || edge.kind === "fn") && !selected && !isFocusedPath;
  const baseOpacity =
    edge.kind === "truth"
      ? 0.45
      : edge.kind === "inferred"
        ? 0.56
        : edge.kind === "fn"
          ? 0.72
          : 0.84;
  const computedOpacity =
    selected || hovered || isFocusedPath || isStepActiveEdge
      ? 1
      : dimmed
        ? 0.16
        : denseGraph
          ? baseOpacity * 0.74
          : baseOpacity;

  const visibleSegment = hasSegmentLength(p1, p2);

  return (
    <group>
      {visibleSegment && (
        <Line
          points={[
            [p1.wx, p1.wy, p1.wz],
            [p2.wx, p2.wy, p2.wz],
          ]}
          color={color}
          lineWidth={
            selected
              ? 3.0
              : isFocusedPath || isStepActiveEdge
                ? 3.3
                : hovered
                  ? 2.4
                  : dimmed
                    ? 0.85
                    : edge.kind === "truth" || edge.kind === "inferred"
                      ? 1.15
                      : edge.kind === "fn"
                        ? 1.25
                        : 1.65
          }
          dashed={dashed}
          dashSize={0.24}
          gapSize={0.14}
          transparent
          opacity={computedOpacity}
        />
      )}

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
  sourceId,
  destinationId,
  journeyFocus,
  pathNodeSet,
  activeStepNodeKey,
  selectedNodeId,
  selectedEdge,
  hoveredKey,
  activeSenders,
  labelElementsRef,
}: {
  nodes: PositionedNode[];
  showLabels: boolean;
  isObserver: boolean;
  sourceId: number;
  destinationId: number | null;
  journeyFocus: JourneyFocusMode;
  pathNodeSet: Set<number>;
  activeStepNodeKey: number | null;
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
      const isOnFocusedPath = !isObserver && pathNodeSet.has(n.key);
      const isStepFocus = journeyFocus === "step_by_step" && activeStepNodeKey === n.key;
      const hideOffPathInDestFocus =
        !isObserver &&
        journeyFocus === "destination_path" &&
        pathNodeSet.size > 0 &&
        !isOnFocusedPath &&
        !isSelected &&
        !isHovered;
      const mustShow =
        isSelected ||
        isHovered ||
        isActive ||
        isStepFocus ||
        isOnFocusedPath ||
        (!isObserver && (n.key === sourceId || (destinationId !== null && n.key === destinationId)));
      if (!showLabels || hideOffPathInDestFocus || (nodes.length > 28 && !mustShow)) {
        el.style.display = "none";
        continue;
      }

      const radius = !isObserver && n.rawEvaluator?.id === sourceId ? 0.27 : 0.22;
      v.set(n.wx, n.wy + radius + 0.17, n.wz);
      v.project(camera);

      if (v.z > 1 || v.z < -1) {
        el.style.display = "none";
        continue;
      }

      const sx = (v.x * 0.5 + 0.5) * size.width;
      const sy = (-v.y * 0.5 + 0.5) * size.height;

      // Keep clear of bottom legend and bottom-left minimap inside the canvas stage
      const inMinimapZone = sx < 166 && sy > size.height - 130;
      if (sx < 24 || sx > size.width - 24 || sy < 18 || sy > size.height - 46 || inMinimapZone) {
        el.style.display = "none";
        continue;
      }

      const box = { x1: sx - 25, y1: sy - 10, x2: sx + 25, y2: sy + 10 };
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
  const journeyFocus = useWorkbenchStore((s) => s.journeyFocus);
  const simTime = useWorkbenchStore((s) => s.simTime);
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
  const selectedEventIdx = useWorkbenchStore((s) => s.selectedEventIdx);
  const selectNode = useWorkbenchStore((s) => s.selectNode);
  const selectEdge = useWorkbenchStore((s) => s.selectEdge);
  const controlsRef = useRef<OrbitControlsImpl | null>(null);

  const isObserver = data.perspective === "observer";
  const sourceId = isObserver ? -1 : (data.source_id ?? 0);
  const destinationId = isObserver ? null : (data.destination_id ?? null);

  const extractedPath = useMemo(() => extractFirstArrivalPath(data), [data]);
  const stepResolution = useMemo(
    () => resolveActiveStepEvent(data, simTime, selectedEventIdx),
    [data, simTime, selectedEventIdx],
  );

  const nodeMap = useMemo(() => {
    const map = new Map<number, PositionedNode>();
    for (const n of nodes) map.set(n.key, n);
    return map;
  }, [nodes]);

  const activeActivity = useMemo(() => {
    const activeSenders = new Set<number>();
    const suppressedNodes = new Set<number>();
    const pulseEvents: { key: string; node: PositionedNode; progress: number }[] = [];
    const activeTreeEdges: { key: string; from: PositionedNode; to: PositionedNode }[] = [];
    const pathFocusEdges: { key: string; from: PositionedNode; to: PositionedNode }[] = [];
    const hopCapsules: {
      key: string;
      pos: [number, number, number];
      from: PositionedNode;
      to: PositionedNode;
    }[] = [];

    if (isObserver) {
      const dur = Math.max(0.25, data.config.transmission_delay * 0.85);
      const seenStamps = new Set<string>();
      for (const tx of data.transmissions as ObserverTransmissionEvent[]) {
        if (
          journeyFocus === "step_by_step" &&
          stepResolution.currentEvent &&
          tx.event_idx !== stepResolution.currentEvent.seq
        ) {
          continue;
        }
        if (
          journeyFocus !== "step_by_step" &&
          (simTime < tx.time - 1e-6 || simTime > tx.time + dur + 1e-6)
        ) {
          continue;
        }
        activeSenders.add(tx.sender_slot);
        const stamp = `${tx.sender_slot}-${tx.time.toFixed(4)}`;
        if (seenStamps.has(stamp)) continue;
        seenStamps.add(stamp);
        const sp = nodeMap.get(tx.sender_slot);
        if (sp) {
          const prog =
            journeyFocus === "step_by_step"
              ? 0.42
              : Math.min(1, Math.max(0, (simTime - tx.time) / dur));
          pulseEvents.push({ key: stamp, node: sp, progress: prog });
        }
      }
    } else {
      if (journeyFocus === "destination_path" && extractedPath.available) {
        for (const [u, v] of extractedPath.directedEdges) {
          const nu = nodeMap.get(u);
          const nv = nodeMap.get(v);
          if (nu && nv) {
            pathFocusEdges.push({ key: `path-${u}-${v}`, from: nu, to: nv });
          }
        }
      }

      if (journeyFocus === "step_by_step" && stepResolution.currentEvent) {
        const ce = stepResolution.currentEvent;
        if (ce.eventType === "suppression") {
          suppressedNodes.add(ce.nodeKey);
        } else if (ce.eventType === "transmission" || ce.eventType === "forwarding") {
          activeSenders.add(ce.senderKey ?? ce.nodeKey);
        }
        if (ce.senderKey !== null && ce.receiverKey !== null && ce.eventType !== "suppression") {
          const sp = nodeMap.get(ce.senderKey);
          const rp = nodeMap.get(ce.receiverKey);
          if (sp && rp) {
            const prog =
              ce.eventType === "reception" || ce.eventType === "delivery"
                ? 0.92
                : ce.eventType === "forwarding"
                  ? 0.12
                  : 0.48;
            hopCapsules.push({
              key: `step-${ce.seq}`,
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
      } else {
        for (const tx of data.transmissions as EvaluatorTransmissionEvent[]) {
          if (journeyFocus === "destination_path") {
            if (!extractedPath.available) continue;
            const edgeKey = canonicalEdgeKey(tx.sender, tx.receiver);
            if (!extractedPath.pathEdgeKeys.has(edgeKey)) continue;
          }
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

      if (journeyFocus !== "destination_path") {
        for (const je of data.journey_events ?? []) {
          if (
            journeyFocus === "full_flooding" &&
            je.event_type === "suppression" &&
            simTime >= je.time - 1e-6 &&
            simTime <= je.time + 0.45
          ) {
            suppressedNodes.add(je.node);
          }
        }
        for (const [u, v] of data.first_arrival_tree_edges ?? []) {
          const nu = nodeMap.get(u);
          const nv = nodeMap.get(v);
          if (!nu || !nv) continue;
          const dt = nv.rawEvaluator?.delivery_time;
          if (dt === null || dt === undefined || simTime >= dt - 1e-6) {
            activeTreeEdges.push({ key: `tree-${u}-${v}`, from: nu, to: nv });
          }
        }
      }
    }
    return { activeSenders, suppressedNodes, pulseEvents, activeTreeEdges, pathFocusEdges, hopCapsules };
  }, [data, extractedPath, isObserver, journeyFocus, nodeMap, simTime, stepResolution]);

  const selectedEdgeKey = selectedEdge
    ? `${Math.min(selectedEdge[0], selectedEdge[1])}-${Math.max(selectedEdge[0], selectedEdge[1])}`
    : null;

  return (
    <>
      <color attach="background" args={["#F8FAFC"]} />
      <ambientLight intensity={0.95} />
      <directionalLight position={[8, 16, 10]} intensity={1.1} color="#FFFFFF" />
      <directionalLight position={[-8, 6, -10]} intensity={0.45} color="#E2E8F0" />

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
        sourceId={sourceId}
        destinationId={destinationId}
        journeyFocus={journeyFocus}
        pathNodeSet={extractedPath.pathNodeSet}
        activeStepNodeKey={journeyFocus === "step_by_step" ? stepResolution.activeNodeKey : null}
        selectedNodeId={selectedNodeId}
        selectedEdge={selectedEdge}
        hoveredKey={hoveredKey}
        activeSenders={activeActivity.activeSenders}
        labelElementsRef={labelElementsRef}
      />

      {layers.grid && (
        <>
          <gridHelper args={[11, 11, "#CBD4DF", "#E5E9F0"]} position={[0, 0, 0]} />
          <Line
            points={[
              [-5.5, 0.005, -5.5],
              [5.5, 0.005, -5.5],
              [5.5, 0.005, 5.5],
              [-5.5, 0.005, 5.5],
              [-5.5, 0.005, -5.5],
            ]}
            color="#AEB8C6"
            lineWidth={1.1}
          />
        </>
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
              color={selectedEdge === null && n.key === selectedNodeId ? "#C58A35" : "#B8C2CF"}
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
          const isFocusedPath =
            !isObserver &&
            journeyFocus === "destination_path" &&
            extractedPath.available &&
            extractedPath.pathEdgeKeys.has(edge.key);
          const isStepActiveEdge =
            !isObserver &&
            journeyFocus === "step_by_step" &&
            stepResolution.activeEdgeKey === edge.key;
          const dimmed =
            !isObserver &&
            ((journeyFocus === "destination_path" &&
              ((extractedPath.available && !isFocusedPath) ||
                extractedPath.reason === "unreachable")) ||
              (journeyFocus === "step_by_step" &&
                !isStepActiveEdge &&
                !stepResolution.traversedEdgeKeys.has(edge.key)));
          return (
            <ClickableEdge
              key={edge.key}
              edge={edge}
              p1={p1}
              p2={p2}
              selected={edge.key === selectedEdgeKey}
              hovered={hoveredKey === `edge:${edge.key}`}
              denseGraph={nodes.length > 32}
              isFocusedPath={isFocusedPath}
              isStepActiveEdge={isStepActiveEdge}
              dimmed={dimmed}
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
          <group key={`pulse-${p.key}`} position={[p.node.wx, p.node.wy, p.node.wz]}>
            <mesh
              position={[0, 0.04, 0]}
              rotation={[-Math.PI / 2, 0, 0]}
              scale={[1.15 + p.progress * 2.4, 1.15 + p.progress * 2.4, 1]}
            >
              <ringGeometry args={[0.28, 0.4, 36]} />
              <meshBasicMaterial
                color="#D97706"
                transparent
                opacity={Math.max(0.22, (1 - p.progress) * 0.92)}
                depthWrite={false}
                side={THREE.DoubleSide}
              />
            </mesh>
            <mesh
              position={[0, 0.34 + p.progress * 0.36, 0]}
              scale={1 - 0.35 * p.progress}
            >
              <sphereGeometry args={[0.11, 14, 14]} />
              <meshStandardMaterial
                color="#D97706"
                emissive="#D97706"
                emissiveIntensity={0.28}
                roughness={0.32}
                metalness={0.1}
              />
            </mesh>
          </group>
        ))}

      {!isObserver &&
        journeyFocus === "destination_path" &&
        activeActivity.pathFocusEdges.map((pe) =>
          hasSegmentLength(pe.from, pe.to) ? (
            <Line
              key={pe.key}
              points={[
                [pe.from.wx, pe.from.wy + 0.025, pe.from.wz],
                [pe.to.wx, pe.to.wy + 0.025, pe.to.wz],
              ]}
              color="#0D9488"
              lineWidth={3.6}
              transparent
              opacity={0.96}
            />
          ) : null,
        )}

      {layers.activity &&
        !isObserver &&
        journeyFocus === "full_flooding" &&
        data.perspective === "evaluator_truth" &&
        activeActivity.activeTreeEdges.map((te) =>
          hasSegmentLength(te.from, te.to) ? (
            <Line
              key={te.key}
              points={[
                [te.from.wx, te.from.wy + 0.015, te.from.wz],
                [te.to.wx, te.to.wy + 0.015, te.to.wz],
              ]}
              color="#0D9488"
              lineWidth={2.2}
              transparent
              opacity={0.78}
            />
          ) : null,
        )}

      {layers.activity &&
        !isObserver &&
        activeActivity.hopCapsules.map((h) => (
          <group key={h.key}>
            {hasSegmentLength(h.from, h.to) && (
              <Line
                points={[
                  [h.from.wx, h.from.wy, h.from.wz],
                  [h.to.wx, h.to.wy, h.to.wz],
                ]}
                color="#2B4C7E"
                lineWidth={2.2}
                transparent
                opacity={0.85}
              />
            )}
            <mesh position={h.pos}>
              <sphereGeometry args={[0.115, 12, 12]} />
              <meshStandardMaterial color="#C58A35" roughness={0.35} metalness={0.1} />
            </mesh>
          </group>
        ))}

      {nodes.map((n) => {
        const isSelected = selectedEdge === null && n.key === selectedNodeId;
        const isHovered = hoveredKey === `node:${n.key}`;
        const isActiveSender = activeActivity.activeSenders.has(n.key);
        const isDestination = !isObserver && destinationId !== null && n.key === destinationId;
        const isSuppressed = !isObserver && activeActivity.suppressedNodes.has(n.key);
        const isOnPath =
          !isObserver &&
          journeyFocus === "destination_path" &&
          extractedPath.available &&
          extractedPath.pathNodeSet.has(n.key);
        const isFadedInDestFocus =
          !isObserver &&
          journeyFocus === "destination_path" &&
          ((extractedPath.available && !isOnPath) ||
            (extractedPath.reason === "unreachable" && n.key !== sourceId && !isDestination)) &&
          !isSelected &&
          !isHovered;
        const isStepActiveNode =
          journeyFocus === "step_by_step" && stepResolution.activeNodeKey === n.key;
        const stepRingColor =
          stepResolution.currentEvent?.eventType === "suppression"
            ? "#D34C55"
            : stepResolution.currentEvent?.eventType === "delivery"
              ? "#0D9488"
              : stepResolution.currentEvent?.eventType === "reception"
                ? "#2563EB"
                : "#D97706";
        const radius =
          !isObserver && (n.rawEvaluator?.id === sourceId || isDestination)
            ? 0.27
            : isOnPath || isStepActiveNode
              ? 0.24
              : isFadedInDestFocus
                ? 0.17
                : 0.22;
        const color = isFadedInDestFocus
          ? "#CBD5E1"
          : nodeColor(n, isObserver, isActiveSender, simTime, sourceId, destinationId);
        const dstReached =
          isDestination &&
          Boolean(n.rawEvaluator?.delivered) &&
          (n.rawEvaluator?.delivery_time === null ||
            n.rawEvaluator?.delivery_time === undefined ||
            simTime >= n.rawEvaluator.delivery_time - 1e-6);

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
                color={isSelected ? "#C58A35" : isHovered ? "#1E293B" : color}
                roughness={0.38}
                metalness={0.1}
                transparent={isFadedInDestFocus}
                opacity={isFadedInDestFocus ? 0.28 : 1}
              />
            </mesh>

            <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.005, 0]}>
              <ringGeometry args={[radius + 0.01, radius + 0.032, 24]} />
              <meshBasicMaterial
                color={
                  isStepActiveNode
                    ? stepRingColor
                    : isOnPath
                      ? "#0D9488"
                      : isDestination
                        ? dstReached
                          ? "#0D9488"
                          : "#4F46E5"
                        : "#475569"
                }
                transparent
                opacity={isFadedInDestFocus ? 0.12 : isDestination || isOnPath || isStepActiveNode ? 0.92 : 0.42}
                side={THREE.DoubleSide}
              />
            </mesh>

            {isSuppressed && layers.activity && (
              <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]}>
                <ringGeometry args={[radius + 0.04, radius + 0.095, 24]} />
                <meshBasicMaterial color="#D34C55" transparent opacity={0.82} side={THREE.DoubleSide} />
              </mesh>
            )}

            {(isSelected || isHovered || isDestination || isOnPath || isStepActiveNode) && (
              <mesh rotation={[-Math.PI / 2, 0, 0]}>
                <ringGeometry args={[radius + 0.06, radius + 0.115, 24]} />
                <meshBasicMaterial
                  color={
                    isSelected
                      ? "#C58A35"
                      : isStepActiveNode
                        ? stepRingColor
                        : isHovered
                          ? "#0F766E"
                          : isDestination
                            ? dstReached
                              ? "#0D9488"
                              : "#4F46E5"
                            : "#0D9488"
                  }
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
