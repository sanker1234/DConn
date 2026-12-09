import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useMemo, useRef } from "react";
import type {
  EvaluatorTransmissionEvent,
  ObserverTransmissionEvent,
  ScopedSimulationResponse,
} from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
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
}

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
  const dur = Math.max(0.25, data.config.transmission_delay * 0.85);

  const ttlValues = useMemo(() => {
    const s = new Set<number>();
    for (const tx of data.transmissions) s.add(tx.ttl);
    return Array.from(s).sort((a, b) => b - a);
  }, [data.transmissions]);

  const rows: UnifiedEventRow[] = useMemo(() => {
    const q = eventSearch.trim().toLowerCase();
    const out: UnifiedEventRow[] = [];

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
      });
    }
    return out;
  }, [
    data.transmissions,
    data.config.transmission_delay,
    dur,
    eventSearch,
    eventStatusFilter,
    eventTtlFilter,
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
            columnHelper.display({
              id: "receiver_hidden",
              header: "Receiver",
              cell: () => <span style={{ color: "var(--text-muted)" }}>Hidden (Observer)</span>,
            }),
          ]
        : [
            columnHelper.display({
              id: "hop",
              header: "Recorded Hop",
              cell: (info) => {
                const r = info.row.original;
                return `node-${r.senderKey} -> node-${r.receiverId}`;
              },
            }),
            columnHelper.accessor("senderVisible", {
              header: "Visible Sender",
              cell: (info) => {
                const v = info.getValue();
                return v.length > 14 ? `${v.slice(0, 14)}..` : v;
              },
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
    estimateSize: () => 24,
    overscan: 12,
  });

  const activeDetail =
    rows.find((r) => r.idx === selectedEventIdx) ??
    rows.find((r) => r.status === "active") ??
    rows[0] ??
    null;

  const virtualItems = virtualizer.getVirtualItems();
  const paddingTop = virtualItems.length > 0 ? virtualItems[0].start : 0;
  const paddingBottom =
    virtualItems.length > 0
      ? virtualizer.getTotalSize() - virtualItems[virtualItems.length - 1].end
      : 0;

  return (
    <section className="wb-console-shell" aria-label="Playback and Event Console">
      <PlaybackBar data={data} timelineMax={timelineMax} />

      <div className="wb-ev-toolbar">
        <div className="wb-toolbar-group">
          <span className="wb-dock-title">
            Event Console ({isObserver ? "Observer-Visible" : "Evaluator Trace"})
          </span>
          <span className={`wb-scope-tag ${isObserver ? "is-obs" : "is-eval"}`}>
            {rows.length}/{data.transmissions.length}
          </span>
        </div>

        <div className="wb-toolbar-group">
          <input
            type="text"
            className="wb-input"
            placeholder={
              isObserver ? "Filter visible sender / #..." : "Filter node / sender / #..."
            }
            value={eventSearch}
            onChange={(e) => setEventSearch(e.target.value)}
            style={{ width: 195 }}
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
              <col style={{ width: 52 }} />
              <col style={{ width: 88 }} />
              <col style={{ width: "28%" }} />
              <col style={{ width: "28%" }} />
              <col style={{ width: 48 }} />
              <col style={{ width: 72 }} />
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
                    const isSel = selectedEventIdx === orig.idx;
                    const isAct = orig.status === "active";
                    return (
                      <tr
                        key={row.id}
                        style={{ height: 24 }}
                        className={`wb-ev-row ${isSel ? "is-selected" : isAct ? "is-active" : ""}`}
                        onClick={() =>
                          selectEvent(
                            orig.idx,
                            Math.min(timelineMax, orig.time + 0.05),
                            orig.senderKey,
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
              <div style={{ color: "var(--text)", fontWeight: 600 }}>
                ▸ Simulation Event #{activeDetail.idx} ({activeDetail.status.toUpperCase()})
              </div>
              <div style={{ paddingLeft: 12, color: "var(--text-dim)" }}>
                <div>
                  • Sim Timestamp: <span style={{ color: "var(--text)" }}>{activeDetail.time.toFixed(6)} u</span>
                </div>
                <div>
                  • Message ID: <span style={{ color: "var(--text)" }}>{activeDetail.messageId}</span>
                </div>
                <div>
                  • Remaining TTL: <span style={{ color: "var(--text)" }}>{activeDetail.ttl}</span>
                </div>
                <div>
                  • Visible Sender:{" "}
                  <span style={{ color: "var(--accent-primary-text)" }}>{activeDetail.senderVisible}</span>
                </div>
                {isObserver ? (
                  <>
                    <div style={{ color: "var(--text-muted)" }}>
                      • Receiver Identity: Stripped in Observer (Public) perspective
                    </div>
                    <div style={{ color: "var(--text-dim)" }}>
                      • Disclosure Scope:{" "}
                      {data.telemetry.disclosure_mode === "minimum_disclosure_token"
                        ? "Minimum-disclosure tokens (unlinked)"
                        : "Ordinary neighbour list"}
                    </div>
                  </>
                ) : (
                  <>
                    <div>
                      • Internal Hop:{" "}
                      <span style={{ color: "var(--warning-text)" }}>
                        node-{activeDetail.senderKey} → node-{activeDetail.receiverId}
                      </span>
                    </div>
                    <div>
                      • Receiver First Delivery:{" "}
                      <span style={{ color: "var(--text)" }}>
                        {activeDetail.deliveryTime !== null
                          ? `${activeDetail.deliveryTime.toFixed(6)} u`
                          : "Duplicate / unrecorded"}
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
