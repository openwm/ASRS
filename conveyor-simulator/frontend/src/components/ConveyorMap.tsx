import React from "react";
import type { ConveyorLayout, ConveyorCarton, Segment, Waypoint } from "../types";

const CARRIER_COLORS: Record<string, string> = {
  FedEx: "#3b82f6",
  UPS: "#92400e",
  DHL: "#ef4444",
};
const DEFAULT_COLOR = "#64748b";

function getCartonColor(carrier: string | null): string {
  if (!carrier) return DEFAULT_COLOR;
  return CARRIER_COLORS[carrier] ?? DEFAULT_COLOR;
}

function interpolateOnSegment(seg: Segment, t: number): Waypoint {
  const totalLen = seg.length;
  let remaining = Math.max(0, Math.min(1, t)) * totalLen;
  for (let i = 1; i < seg.waypoints.length; i++) {
    const dx = seg.waypoints[i].x - seg.waypoints[i - 1].x;
    const dy = seg.waypoints[i].y - seg.waypoints[i - 1].y;
    const subLen = Math.sqrt(dx * dx + dy * dy);
    if (remaining <= subLen || i === seg.waypoints.length - 1) {
      const r = subLen > 0 ? remaining / subLen : 0;
      return {
        x: seg.waypoints[i - 1].x + r * dx,
        y: seg.waypoints[i - 1].y + r * dy,
      };
    }
    remaining -= subLen;
  }
  return seg.waypoints[seg.waypoints.length - 1];
}

function BeltPath({ seg, color = "#cbd5e1", width = 10 }: { seg: Segment; color?: string; width?: number }) {
  const pts = seg.waypoints.map((w) => `${w.x},${w.y}`).join(" ");
  return (
    <polyline
      points={pts}
      fill="none"
      stroke={color}
      strokeWidth={width}
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  );
}

interface Props {
  layout: ConveyorLayout;
  cartons: ConveyorCarton[];
}

export default function ConveyorMap({ layout, cartons }: Props) {
  const { viewbox_width, viewbox_height, segments } = layout;

  const stationSegs = Object.values(segments).filter((s) => s.type === "station");
  const closerSegs = Object.values(segments).filter((s) => s.type === "closer");
  const rampSegs = Object.values(segments).filter((s) => s.type === "ramp");

  // Belt paths: include ramp and closer so the conveyor runs through every machine
  const beltSegs = Object.values(segments).filter(
    (s) => s.type === "belt" || s.type === "spur" || s.type === "ramp" || s.type === "closer"
  );
  const mergeSeg = Object.values(segments).filter((s) => s.id.startsWith("merge_"));

  return (
    <svg
      viewBox={`0 0 ${viewbox_width} ${viewbox_height}`}
      className="w-full h-full"
      style={{ background: "#f8fafc" }}
    >
      {/* ── Belt paths ─────────────────────────────────────────────────── */}
      {[...beltSegs, ...mergeSeg].map((seg) => (
        <BeltPath key={seg.id} seg={seg} />
      ))}

      {/* ── Pick stations — top-view workstation (person + table) ──────── */}
      {stationSegs.map((seg) => {
        const x = seg.waypoints[0].x;
        return (
          <g key={seg.id}>
            {/* Station area background */}
            <rect
              x={x - 30}
              y={264}
              width={60}
              height={82}
              rx={6}
              fill="#e0e7ff"
              stroke="#6366f1"
              strokeWidth={1.5}
            />

            {/* Belt channel through station (narrow strip) */}
            <rect
              x={x - 5}
              y={264}
              width={10}
              height={82}
              rx={2}
              fill="#c7d2fe"
            />

            {/* Operator — head (circle, top view) */}
            <circle cx={x + 18} cy={274} r={9} fill="#3730a3" />
            {/* Operator — body (ellipse below head) */}
            <ellipse
              cx={x + 18}
              cy={289}
              rx={7}
              ry={9}
              fill="#4338ca"
              opacity={0.7}
            />

            {/* Work table / pick surface */}
            <rect
              x={x + 5}
              y={282}
              width={10}
              height={18}
              rx={2}
              fill="#a5b4fc"
              stroke="#6366f1"
              strokeWidth={0.75}
            />

            {/* Station label */}
            <text
              x={x}
              y={358}
              textAnchor="middle"
              fontSize={9}
              fill="#4338ca"
              fontWeight="700"
            >
              {seg.station_id}
            </text>
          </g>
        );
      })}

      {/* ── Closing machines — transparent overlay centred on conveyor ─── */}
      {/* Belt is drawn underneath (via beltSegs); box sits over the belt  */}
      {closerSegs.map((seg) => {
        const x = seg.waypoints[0].x;
        const closerId = x < 700 ? "CLOSER-01" : "CLOSER-02";
        // Mid-point between station bottom (~y=358) and sorter label (~y=664)
        const cy = 511;
        const bw = 38;
        const bh = 68;
        return (
          <g key={seg.id}>
            <rect
              x={x - bw / 2}
              y={cy - bh / 2}
              width={bw}
              height={bh}
              rx={6}
              fill="#fef3c7"
              fillOpacity={0.45}
              stroke="#d97706"
              strokeWidth={1.5}
            />
            <text
              x={x}
              y={cy + 4}
              textAnchor="middle"
              fontSize={8}
              fill="#92400e"
              fontWeight="600"
            >
              {closerId}
            </text>
          </g>
        );
      })}

      {/* ── Sorter label (no background) ────────────────────────────────── */}
      <text
        x={700}
        y={664}
        textAnchor="middle"
        fontSize={10}
        fill="#16a34a"
        fontWeight="700"
        letterSpacing={1}
      >
        SORTER
      </text>

      {/* ── Ramp labels below conveyor lines ────────────────────────────── */}
      {rampSegs.map((seg) => {
        const x = seg.waypoints[0].x;
        const rampId = seg.ramp_id ?? 0;
        return (
          <text
            key={seg.id}
            x={x}
            y={882}
            textAnchor="middle"
            fontSize={10}
            fill="#475569"
            fontWeight="600"
          >
            R{rampId}
          </text>
        );
      })}

      {/* ── Carton rectangles ───────────────────────────────────────────── */}
      {cartons.map((carton) => {
        const seg = segments[carton.segment_id];
        if (!seg) return null;
        const pos = interpolateOnSegment(seg, carton.position);
        const fill = getCartonColor(carton.carrier);
        const opacity = carton.status === "on_ramp" ? 0.6 : 1;
        return (
          <g
            key={carton.id}
            transform={`translate(${pos.x - 9}, ${pos.y - 6})`}
            style={{ transition: "transform 0.1s linear" }}
            opacity={opacity}
          >
            <title>{`SSCC: ${carton.sscc || carton.id}\nSO #${carton.so_id}${carton.carrier ? ` · ${carton.carrier}` : ""}`}</title>
            <rect width={18} height={12} rx={2} fill={fill} />
            {carton.status === "waiting_pick" && (
              <rect
                width={18}
                height={12}
                rx={2}
                fill="none"
                stroke="#fbbf24"
                strokeWidth={2}
                strokeDasharray="3 2"
              >
                <animate
                  attributeName="opacity"
                  values="1;0.3;1"
                  dur="1s"
                  repeatCount="indefinite"
                />
              </rect>
            )}
          </g>
        );
      })}

      {/* ── Legend ──────────────────────────────────────────────────────── */}
      <g transform="translate(20, 20)">
        {Object.entries(CARRIER_COLORS).map(([carrier, color], i) => (
          <g key={carrier} transform={`translate(${i * 90}, 0)`}>
            <rect width={14} height={10} rx={2} fill={color} />
            <text x={18} y={10} fontSize={10} fill="#475569">
              {carrier}
            </text>
          </g>
        ))}
        <g transform="translate(270, 0)">
          <rect width={14} height={10} rx={2} fill={DEFAULT_COLOR} />
          <text x={18} y={10} fontSize={10} fill="#475569">
            Other
          </text>
        </g>
      </g>
    </svg>
  );
}
