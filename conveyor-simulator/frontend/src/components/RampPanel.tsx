import React from "react";
import type { RampStatus } from "../types";

const CARRIER_RAMP_GROUPS: Record<string, number[]> = {
  FedEx: [1, 2, 3],
  UPS: [4, 5, 6],
  DHL: [7, 8, 9],
};

function carrierForRamp(rampId: number): string | null {
  for (const [carrier, ids] of Object.entries(CARRIER_RAMP_GROUPS)) {
    if (ids.includes(rampId)) return carrier;
  }
  return null;
}

interface Props {
  ramps: RampStatus[];
}

export default function RampPanel({ ramps }: Props) {
  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">
        Dispatch Ramps
      </h2>
      <div className="grid grid-cols-5 gap-1">
        {ramps.map((ramp) => {
          const carrier = carrierForRamp(ramp.id);
          const busy = ramp.carton_count > 0;
          return (
            <div
              key={ramp.id}
              className={`rounded border text-center px-1 py-2 text-xs font-semibold ${
                busy
                  ? "border-green-400 bg-green-50 text-green-700"
                  : "border-slate-200 bg-slate-50 text-slate-500"
              }`}
            >
              <div className="text-base font-bold">R{ramp.id}</div>
              {carrier && (
                <div className="text-[9px] text-slate-500 leading-tight">{carrier}</div>
              )}
              {!carrier && (
                <div className="text-[9px] text-slate-400 leading-tight">other</div>
              )}
              <div className="mt-0.5 text-[11px]">{ramp.carton_count}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
