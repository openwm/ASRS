import React from "react";
import type { ConveyorCarton } from "../types";

const STATUS_BADGE: Record<string, string> = {
  traveling: "bg-blue-100 text-blue-700",
  waiting_pick: "bg-yellow-100 text-yellow-700",
  waiting_close: "bg-orange-100 text-orange-700",
  on_ramp: "bg-green-100 text-green-700",
};

interface Props {
  cartons: ConveyorCarton[];
}

export default function CartonPanel({ cartons }: Props) {
  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">
        Active Cartons ({cartons.length})
      </h2>
      {cartons.length === 0 && (
        <p className="text-xs text-slate-400 italic">No cartons in system</p>
      )}
      <div className="flex flex-col gap-1 max-h-72 overflow-y-auto">
        {cartons.map((c) => (
          <div
            key={c.id}
            className="rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] text-slate-700 tracking-tight" title={`SSCC: ${c.sscc}`}>
                {c.sscc || c.id.slice(0, 8) + "…"}
              </span>
              <span
                className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                  STATUS_BADGE[c.status] ?? "bg-slate-100 text-slate-600"
                }`}
              >
                {c.status.replace(/_/g, " ")}
              </span>
            </div>
            <div className="text-slate-400 mt-0.5">
              SO #{c.so_id} · {c.station_id}
              {c.ramp_id != null && ` · R${c.ramp_id}`}
              {c.carrier && ` · ${c.carrier}`}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
