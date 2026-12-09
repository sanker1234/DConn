import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";

const MIN_ZOOM = 0.5;
const MAX_ZOOM = 2.6;
const ZOOM_STEP = 0.2;

function clampZoom(z: number): number {
  return Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, Number(z.toFixed(2))));
}

/** Shared pan, button/wheel zoom, hover, and keyboard interaction state for SVG forensic canvases. */
export function useForensicCanvasControls() {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragState, setDragState] = useState<{
    startX: number;
    startY: number;
    origX: number;
    origY: number;
  } | null>(null);
  const [hoveredNodeKey, setHoveredNodeKey] = useState<number | null>(null);
  const [hoveredEdgeKey, setHoveredEdgeKey] = useState<string | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const onWheel = (ev: WheelEvent) => {
      ev.preventDefault();
      const factor = ev.deltaY < 0 ? 1.12 : 1 / 1.12;
      setZoom((z) => clampZoom(z * factor));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const zoomIn = () => setZoom((z) => clampZoom(z + ZOOM_STEP));
  const zoomOut = () => setZoom((z) => clampZoom(z - ZOOM_STEP));
  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const onPointerDown = (ev: PointerEvent<HTMLDivElement>) => {
    if ((ev.target as HTMLElement).closest("[data-interactive='true']")) return;
    setDragState({
      startX: ev.clientX,
      startY: ev.clientY,
      origX: pan.x,
      origY: pan.y,
    });
  };

  const onPointerMove = (ev: PointerEvent<HTMLDivElement>) => {
    if (!dragState) return;
    setPan({
      x: dragState.origX + (ev.clientX - dragState.startX),
      y: dragState.origY + (ev.clientY - dragState.startY),
    });
  };

  const endDrag = () => setDragState(null);

  const onInteractiveKeyDown = (ev: KeyboardEvent<SVGGElement>, onActivate: () => void) => {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      onActivate();
    }
  };

  return {
    wrapRef,
    zoom,
    pan,
    zoomPercent: Math.round(zoom * 100),
    hoveredNodeKey,
    setHoveredNodeKey,
    hoveredEdgeKey,
    setHoveredEdgeKey,
    zoomIn,
    zoomOut,
    resetView,
    onPointerDown,
    onPointerMove,
    endDrag,
    onInteractiveKeyDown,
  };
}
