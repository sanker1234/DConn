import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useMemo, useRef, useState } from "react";
import type {
  EvaluatorJourneyEvent,
  EvaluatorTransmissionEvent,
  JourneyEventType,
  ObserverTransmissionEvent,
  ScopedSimulationResponse,
} from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import { resolveActiveStepEvent } from "../../utils/journeyFocus";
import { PlaybackBar } from "./PlaybackBar";

interface EventConsoleProps {
  data: ScopedSimulationResponse;
  timelineMax: number;
}

interface UnifiedEventRow {
  idx: number;
  time: number;
  ttl: number;
  senderVisible: string;
  messageId: string;
  status: "active" | "done" | "wait";
  senderKey: number;
  receiverId: number | null;
  deliveryTime: number | null;
  eventType: JourneyEventType;
  nodeId: number | null;
  isDestination: boolean;
}

const JOURNEY_TYPE_LABELS: Record<JourneyEventType, string> = {
  transmission: "TX",
  reception: "RX",
  forwarding: "FWD",
  suppression: "DROP",
  delivery: "DEL",
};

const columnHelper = createColumnHelper<UnifiedEventRow>();

export function EventConsole({ data, timelineMax }: EventConsoleProps) {
  const simTime = useWorkbenchStore((s) => s.simTime);
  const selectedEventIdx = useWorkbenchStore((s) => s.selectedEventIdx);
  const selectEvent = useWorkbenchStore((s) => s.selectEvent);
  const eventSearch = useWorkbenchStore((s) => s.eventSearch);
  const setEventSearch = useWorkbenchStore((s) => s.setEventSearch);
  const eventTtlFilter = useWorkbenchStore((s) => s.eventTtlFilter);
  const setEventTtlFilter = useWorkbenchStore((s) => s.setEventTtlFilter);
  const eventStatusFilter = useWorkbenchStore((s) => s.eventStatusFilter);
  const setEventStatusFilter = useWorkbenchStore((s) => s.setEventStatusFilter);

  const isObserver = data.perspective === "observer";
  const journeyEvents = data.perspective !== "observer" ? data.journey_events : undefined;
  const journeyFocus = useWorkbenchStore((s) => s.journeyFocus);
  const dur = Math.max(0.25, data.config.transmission_delay * 0.85);
  const [eventTypeFilter, setEventTypeFilter] = useState<"all" | JourneyEventType>("all");

  const hasJourneyEvents = Boolean(journeyEvents?.length);
  const stepResolution = useMemo(
    () => resolveActiveStepEvent(data, simTime, selectedEventIdx),
    [data, simTime, selectedEventIdx],
  );

  const ttlValues = useMemo(() => {
    const s = new Set<number>();
    if (journeyEvents?.length) {
      for (const je of journeyEvents) s.add(je.ttl);
    } else {
      for (const tx of data.transmissions) s.add(tx.ttl);
    }
    return Array.from(s).sort((a, b) => b - a);
  }, [data.transmissions, journeyEvents]);

  const rows: UnifiedEventRow[] = useMemo(() => {
    const q = eventSearch.trim().toLowerCase();
    const out: UnifiedEventRow[] = [];

    if (journeyEvents && journeyEvents.length > 0) {
      const windowSpan = Math.max(0.2, data.config.transmission_delay * 0.65);
      for (const je of journeyEvents as EvaluatorJourneyEvent[]) {
        const status: "active" | "done" | "wait" =
          simTime >= je.time - 1e-6 && simTime <= je.time + windowSpan + 1e-6
            ? "active"
            : simTime > je.time + windowSpan + 1e-6
              ? "done"
              : "wait";

        if (eventTypeFilter !== "all" && je.event_type !== eventTypeFilter) continue;
        if (eventStatusFilter !== "all" && status !== eventStatusFilter) continue;
        if (eventTtlFilter !== "all" && String(je.ttl) !== eventTtlFilter) continue;

        if (q) {
          const hay =
            `#${je.seq} ${je.event_type} node-${je.node} node-${je.sender} ${je.receiver !== null ? `node-${je.receiver}` : ""} ${je.sender_visible} ${je.message_id}`.toLowerCase();
          if (!hay.includes(q)) continue;
        }

        out.push({
          idx: je.seq,
          time: je.time,
          ttl: je.ttl,
          senderVisible: je.sender_visible,
          messageId: je.message_id,
          status,
          senderKey: je.sender,
          receiverId: je.receiver,
          deliveryTime: je.event_type === "delivery" ? je.time : null,
          eventType: je.event_type,
          nodeId: je.node,
          isDestination: je.is_destination,
        });
      }
      return out;
    }

    for (const tx of data.transmissions) {
      const end =
        !isObserver && (tx as EvaluatorTransmissionEvent).delivery_time !== null
          ? Math.min(
              (tx as EvaluatorTransmissionEvent).delivery_time as number,
              tx.time + Math.max(0.25, data.config.transmission_delay) * 1.35,
            )
          : tx.time + dur;
      const status: "active" | "done" | "wait" =
        simTime >= tx.time - 1e-6 && simTime <= end + 1e-6
          ? "active"
          : simTime > end + 1e-6
          ? "done"
          : "wait";

      if (eventStatusFilter !== "all" && status !== eventStatusFilter) continue;
      if (eventTtlFilter !== "all" && String(tx.ttl) !== eventTtlFilter) continue;

      const senderKey = isObserver
        ? (tx as ObserverTransmissionEvent).sender_slot
        : (tx as EvaluatorTransmissionEvent).sender;
      const receiverId = isObserver
        ? null
        : (tx as EvaluatorTransmissionEvent).receiver;

      if (q) {
        const hay = isObserver
          ? `#${tx.event_idx} ${tx.sender_visible} ${tx.message_id}`.toLowerCase()
          : `#${tx.event_idx} node-${senderKey} node-${receiverId} ${tx.sender_visible} ${tx.message_id}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }

      out.push({
        idx: tx.event_idx,
        time: tx.time,
        ttl: tx.ttl,
        senderVisible: tx.sender_visible,
        messageId: tx.message_id,
        status,
        senderKey,
        receiverId,
        deliveryTime: isObserver ? null : (tx as EvaluatorTransmissionEvent).delivery_time,
        eventType: "transmission",
        nodeId: senderKey,
        isDestination: false,
      });
    }
    return out;
  }, [
    data.transmissions,
    journeyEvents,
    data.config.transmission_delay,
    dur,
    eventSearch,
    eventStatusFilter,
    eventTtlFilter,
    eventTypeFilter,
    isObserver,
    simTime,
  ]);

  const columns = useMemo(
    () => [
      columnHelper.accessor("idx", {
        header: "No.",
        cell: (info) => `#${info.getValue()}`,
      }),
      columnHelper.accessor("time", {
        header: "Sim Time",
        cell: (info) => `${info.getValue().toFixed(4)}u`,
      }),
      ...(isObserver
        ? [
            columnHelper.accessor("senderVisible", {
              header: "Visible Sender",
              cell: (info) => {
                const v = info.getValue();
                return v.startsWith("stable-node-")
                  ? v
                  : v.length > 16
                  ? `${v.slice(0, 8)}..${v.slice(-4)}`
                  : v;
              },
            }),
            columnHelper.accessor("messageId", {
              header: "Message ID",
              cell: (info) => info.getValue(),
            }),
            columnHelper.display({
              id: "receiver_hidden",
              header: "Receiver",
              cell: () => <span style={{ color: "var(--text-muted)" }}>Hidden (Observer)</span>,
            }),
          ]
        : [
            columnHelper.accessor("eventType", {
              header: "Event",
              cell: (info) => {
                const et = info.getValue();
                return (
                  <span className={`wb-jtype-badge is-${et}`}>
                    {JOURNEY_TYPE_LABELS[et]}
                  </span>
                );
              },
            }),
            columnHelper.display({
              id: "hop",
              header: "Node / Hop",
              cell: (info) => {
                const r = info.row.original;
                if (r.receiverId !== null && r.receiverId !== undefined) {
                  return `n${r.senderKey} → n${r.receiverId}${r.isDestination ? " ★" : ""}`;
                }
                return `node-${r.nodeId ?? r.senderKey}${r.isDestination ? " ★" : ""}`;
              },
            }),
            columnHelper.accessor("messageId", {
              header: "Message ID",
              cell: (info) => info.getValue(),
            }),
          ]),
      columnHelper.accessor("ttl", {
        header: "TTL",
        cell: (info) => info.getValue(),
      }),
      columnHelper.accessor("status", {
        header: "State",
        cell: (info) => {
          const st = info.getValue();
          return <span className={`wb-state-badge ${st}`}>{st.toUpperCase()}</span>;
        },
      }),
    ],
    [isObserver],
  );

  const table = useReactTable({
    data: rows,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  const parentRef = useRef<HTMLDivElement>(null);
  const virtualizer = useVirtualizer({
    count: table.getRowModel().rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 22,
    overscan: 12,
  });

  const activeDetail =
    rows.find((r) => r.idx === selectedEventIdx) ??
    (journeyFocus === "step_by_step" && stepResolution.currentEvent
      ? rows.find((r) => r.idx === stepResolution.currentEvent?.seq)
      : undefined) ??
    rows.find((r) => r.status === "active") ??
    rows[0] ??
    null;

  const virtualItems = virtualizer.getVirtualItems();
  const paddingTop = virtualItems.length > 0 ? virtualItems[0].start : 0;
  const paddingBottom =
    virtualItems.length > 0
      ? virtualizer.getTotalSize() - virtualItems[virtualItems.length - 1].end
      : 0;

  const totalRawEvents = hasJourneyEvents
    ? (journeyEvents?.length ?? 0)
    : data.transmissions.length;

  return (
    <section className="wb-console-shell" aria-label="Playback and Event Console">
      <PlaybackBar data={data} timelineMax={timelineMax} />

      <div className="wb-ev-toolbar">
        <div className="wb-toolbar-group" style={{ flexWrap: "wrap" }}>
          <span className="wb-dock-title">
            {isObserver ? "Event Console (Observer-Visible)" : "Message Journey Timeline"}
          </span>
          <span className={`wb-scope-tag ${isObserver ? "is-obs" : "is-eval"}`}>
            {rows.length}/{totalRawEvents}
          </span>
          {!isObserver && (
            <>
              {data.destination_id !== null && data.destination_id !== undefined ? (
                <span
                  className={`wb-delivery-chip ${data.destination_reached ? "is-ok" : "is-miss"}`}
                >
                  {data.destination_reached
                    ? `Delivered node-${data.destination_id} @ ${
                        data.destination_delivery_time !== null &&
                        data.destination_delivery_time !== undefined
                          ? data.destination_delivery_time.toFixed(3)
                          : "0.000"
                      }u`
                    : `Not reached: node-${data.destination_id} (TTL=${data.config.ttl})`}
                </span>
              ) : (
                <span className="wb-delivery-chip is-info">
                  Broadcast · {Math.round(data.delivery_ratio * data.nodes.length)}/
                  {data.nodes.length} reached
                </span>
              )}
              <span className="mono" style={{ fontSize: 10, color: "var(--text-muted)" }}>
                Branches: {data.first_arrival_tree_edges?.length ?? 0} · Drops:{" "}
                {data.duplicate_drops}
              </span>
            </>
          )}
        </div>

        <div className="wb-toolbar-group" style={{ flexWrap: "wrap" }}>
          {!isObserver && hasJourneyEvents && (
            <select
              className="wb-select"
              value={eventTypeFilter}
              onChange={(e) => setEventTypeFilter(e.target.value as "all" | JourneyEventType)}
              aria-label="Filter by journey event type"
            >
              <option value="all">Type: All</option>
              <option value="transmission">TX (Transmission)</option>
              <option value="reception">RX (Reception)</option>
              <option value="forwarding">FWD (Forwarding)</option>
              <option value="suppression">DROP (Suppression)</option>
              <option value="delivery">DEL (Delivery)</option>
            </select>
          )}
          <input
            type="text"
            className="wb-input"
            placeholder={
              isObserver ? "Filter visible sender / msg..." : "Filter node / event / msg..."
            }
            value={eventSearch}
            onChange={(e) => setEventSearch(e.target.value)}
            style={{ width: 175 }}
            aria-label="Filter trace events"
          />

          <select
            className="wb-select"
            value={eventTtlFilter}
            onChange={(e) => setEventTtlFilter(e.target.value)}
            aria-label="Filter by TTL"
          >
            <option value="all">TTL: All</option>
            {ttlValues.map((ttl) => (
              <option key={ttl} value={String(ttl)}>
                TTL: {ttl}
              </option>
            ))}
          </select>

          <div className="wb-persp-group" role="group" aria-label="Filter by event status">
            {(["all", "active", "done", "wait"] as const).map((st) => (
              <button
                key={st}
                type="button"
                className={`wb-persp-btn ${eventStatusFilter === st ? "is-active-obs" : ""}`}
                onClick={() => setEventStatusFilter(st)}
              >
                {st.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="wb-ev-split">
        <div className="wb-ev-table-wrap" ref={parentRef}>
          <table className="wb-ev-table" style={{ tableLayout: "fixed" }}>
            <colgroup>
              <col style={{ width: 46 }} />
              <col style={{ width: 78 }} />
              {isObserver ? (
                <>
                  <col style={{ width: "26%" }} />
                  <col style={{ width: "18%" }} />
                  <col style={{ width: "24%" }} />
                </>
              ) : (
                <>
                  <col style={{ width: 58 }} />
                  <col style={{ width: "26%" }} />
                  <col style={{ width: "22%" }} />
                </>
              )}
              <col style={{ width: 44 }} />
              <col style={{ width: 66 }} />
            </colgroup>
            <thead>
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((header) => (
                    <th key={header.id}>
                      {flexRender(header.column.columnDef.header, header.getContext())}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody>
              {virtualItems.length === 0 ? (
                <tr>
                  <td colSpan={columns.length} style={{ color: "var(--text-muted)", padding: 10 }}>
                    No recorded events match current filter criteria.
                  </td>
                </tr>
              ) : (
                <>
                  {paddingTop > 0 && (
                    <tr>
                      <td
                        colSpan={columns.length}
                        style={{ height: paddingTop, padding: 0, border: "none" }}
                      />
                    </tr>
                  )}
                  {virtualItems.map((vRow) => {
                    const row = table.getRowModel().rows[vRow.index];
                    const orig = row.original;
                    const isSel =
                      selectedEventIdx === orig.idx ||
                      (selectedEventIdx === null &&
                        journeyFocus === "step_by_step" &&
                        stepResolution.currentEvent?.seq === orig.idx);
                    const isAct = orig.status === "active";
                    return (
                      <tr
                        key={row.id}
                        style={{ height: 22 }}
                        className={`wb-ev-row ${isSel ? "is-selected" : isAct ? "is-active" : ""}`}
                        onClick={() =>
                          selectEvent(
                            orig.idx,
                            Math.min(timelineMax, orig.time),
                            orig.nodeId ?? orig.senderKey,
                          )
                        }
                      >
                        {row.getVisibleCells().map((cell) => (
                          <td key={cell.id}>
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                  {paddingBottom > 0 && (
                    <tr>
                      <td
                        colSpan={columns.length}
                        style={{ height: paddingBottom, padding: 0, border: "none" }}
                      />
                    </tr>
                  )}
                </>
              )}
            </tbody>
          </table>
        </div>

        <div className="wb-ev-detail" aria-label="Selected event packet detail">
          <div
            style={{
              color: "var(--text-secondary)",
              textTransform: "uppercase",
              fontSize: 10,
              borderBottom: "1px solid var(--border)",
              paddingBottom: 3,
              marginBottom: 6,
            }}
          >
            Event Detail Tree
          </div>
          {activeDetail ? (
            <div style={{ lineHeight: 1.55 }}>
              <div style={{ color: "var(--text)", fontWeight: 600, marginBottom: 4 }}>
                ▸ Event #{activeDetail.idx}{" "}
                {!isObserver ? `(${activeDetail.eventType.toUpperCase()}) ` : ""}[
                {activeDetail.status.toUpperCase()}]
              </div>
              <div className="wb-ev-tree-list" style={{ color: "var(--text-dim)" }}>
                <div>
                  ├─ Sim Time:{" "}
                  <span style={{ color: "var(--text)", fontWeight: 600 }}>
                    {activeDetail.time.toFixed(6)} u
                  </span>
                </div>
                <div>
                  ├─ Message ID:{" "}
                  <span style={{ color: "var(--text)" }}>{activeDetail.messageId}</span>
                </div>
                {!isObserver && data.payload_label && (
                  <div>
                    ├─ Payload:{" "}
                    <span style={{ color: "var(--text)" }}>{data.payload_label}</span>
                  </div>
                )}
                <div>
                  ├─ Remaining TTL:{" "}
                  <span style={{ color: "var(--text)" }}>{activeDetail.ttl}</span>
                </div>
                <div>
                  ├─ Visible Sender:{" "}
                  <span style={{ color: "var(--accent-secondary-text)", fontWeight: 600 }}>
                    {activeDetail.senderVisible}
                  </span>
                </div>
                {isObserver ? (
                  <>
                    <div style={{ color: "var(--text-muted)" }}>
                      ├─ Receiver Identity: Stripped in Observer (Public) perspective
                    </div>
                    <div style={{ color: "var(--text-dim)" }}>
                      └─ Disclosure Scope:{" "}
                      {data.telemetry.disclosure_mode === "minimum_disclosure_token"
                        ? "Minimum-disclosure tokens (unlinked)"
                        : "Ordinary neighbour list"}
                    </div>
                  </>
                ) : (
                  <>
                    <div>
                      ├─ Event Node:{" "}
                      <span style={{ color: "var(--text)", fontWeight: 600 }}>
                        node-{activeDetail.nodeId ?? activeDetail.senderKey}
                        {activeDetail.isDestination ? " (Intended Destination)" : ""}
                      </span>
                    </div>
                    <div>
                      └─ Hop / Action:{" "}
                      <span style={{ color: "var(--warning-text)", fontWeight: 600 }}>
                        {activeDetail.receiverId !== null && activeDetail.receiverId !== undefined
                          ? `node-${activeDetail.senderKey} → node-${activeDetail.receiverId}`
                          : activeDetail.eventType === "suppression"
                            ? `Duplicate suppressed at node-${activeDetail.nodeId ?? activeDetail.senderKey}`
                            : `Local ${activeDetail.eventType} at node-${activeDetail.nodeId ?? activeDetail.senderKey}`}
                      </span>
                    </div>
                  </>
                )}
              </div>
            </div>
          ) : (
            <div style={{ color: "var(--text-muted)" }}>Select a row to inspect event metadata.</div>
          )}
        </div>
      </div>
    </section>
  );
}
