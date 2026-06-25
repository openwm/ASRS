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

function BeltPath({ seg }: { seg: Segment }) {
  const pts = seg.waypoints.map((w) => `${w.x},${w.y}`).join(" ");
  return (
    <polyline
      points={pts}
      fill="none"
      stroke="#cbd5e1"
      strokeWidth={10}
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
  const sorterSeg = segments["sorter"];
  const rampSegs = Object.values(segments).filter((s) => s.type === "ramp");
  const beltSegs = Object.values(segments).filter(
    (s) => s.type === "belt" || s.type === "spur"
  );
  const mergeSeg = Object.values(segments).filter((s) => s.id.startsWith("merge_"));

  return (
    <svg
      viewBox={`0 0 ${viewbox_width} ${viewbox_height}`}
      className="w-full h-full"
      style={{ background: "#f8fafc" }}
    >
      {/* Belt paths (bottom layer) */}
      {[...beltSegs, ...mergeSeg].map((seg) => (
        <BeltPath key={seg.id} seg={seg} />
      ))}

      {/* Pick station boxes */}
      {stationSegs.map((seg) => {
        const x = seg.waypoints[0].x;
        return (
          <g key={seg.id}>
            <rect
              x={x - 40}
              y={250}
              width={80}
              height={140}
              rx={8}
              fill="#e0e7ff"
              stroke="#6366f1"
              strokeWidth={2}
            />
            <text
              x={x}
              y={326}
              textAnchor="middle"
              fontSize={11}
              fill="#4338ca"
              fontWeight="600"
            >
              {seg.station_id}
            </text>
          </g>
        );
      })}

      {/* Closing machine boxes */}
      {closerSegs.map((seg) => {
        const x = seg.waypoints[0].x;
        const closerId = x < 700 ? "CLOSER-01" : "CLOSER-02";
        return (
          <g key={seg.id}>
            <rect
              x={x - 40}
              y={490}
              width={80}
              height={140}
              rx={8}
              fill="#fef3c7"
              stroke="#d97706"
              strokeWidth={2}
            />
            <text
              x={x}
              y={566}
              textAnchor="middle"
              fontSize={11}
              fill="#92400e"
              fontWeight="600"
            >
              {closerId}
            </text>
          </g>
        );
      })}

      {/* Sorter box */}
      {sorterSeg && (
        <g>
          <rect
            x={sorterSeg.waypoints[0].x - 70}
            y={645}
            width={140}
            height={130}
            rx={8}
            fill="#dcfce7"
            stroke="#16a34a"
            strokeWidth={2}
          />
          <text
            x={sorterSeg.waypoints[0].x}
            y={718}
            textAnchor="middle"
            fontSize={13}
            fill="#15803d"
            fontWeight="700"
          >
            SORTER
          </text>
        </g>
      )}

      {/* Ramp slots */}
      {rampSegs.map((seg) => {
        const x = seg.waypoints[0].x;
        const rampId = seg.ramp_id ?? 0;
        return (
          <g key={seg.id}>
            <rect
              x={x - 50}
              y={760}
              width={100}
              height={95}
              rx={6}
              fill="#f1f5f9"
              stroke="#94a3b8"
              strokeWidth={1.5}
            />
            <text
              x={x}
              y={816}
              textAnchor="middle"
              fontSize={12}
              fill="#475569"
              fontWeight="600"
            >
              R{rampId}
            </text>
          </g>
        );
      })}

      {/* Carton rectangles */}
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

      {/* Legend */}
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
