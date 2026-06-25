import React, { useState } from "react";
import { useCreateCarton } from "../hooks/useConveyor";

const STATIONS = ["STA-01", "STA-02", "STA-03"];
const CARRIERS = ["FedEx", "UPS", "DHL", "Other"];

export default function ControlPanel() {
  const [station, setStation] = useState("STA-01");
  const [carrier, setCarrier] = useState("FedEx");
  const [soId, setSoId] = useState("1");
  const createCarton = useCreateCarton();

  function inject() {
    createCarton.mutate({
      carton_id: crypto.randomUUID(),
      so_id: parseInt(soId, 10) || 1,
      station_id: station,
      carrier: carrier === "Other" ? undefined : carrier,
    });
  }

  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-sm font-semibold text-slate-700 uppercase tracking-wide">
        Test Controls
      </h2>
      <div className="flex flex-col gap-2 bg-slate-50 border border-slate-200 rounded p-3">
        <div className="flex flex-col gap-1">
          <label className="text-xs text-slate-500">SO ID</label>
          <input
            type="number"
            value={soId}
            onChange={(e) => setSoId(e.target.value)}
            className="border border-slate-200 rounded px-2 py-1 text-sm w-full"
            min="1"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-slate-500">Station</label>
          <select
            value={station}
            onChange={(e) => setStation(e.target.value)}
            className="border border-slate-200 rounded px-2 py-1 text-sm w-full"
          >
            {STATIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-xs text-slate-500">Carrier</label>
          <select
            value={carrier}
            onChange={(e) => setCarrier(e.target.value)}
            className="border border-slate-200 rounded px-2 py-1 text-sm w-full"
          >
            {CARRIERS.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <button
          onClick={inject}
          disabled={createCarton.isPending}
          className="mt-1 rounded bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {createCarton.isPending ? "Injecting…" : "Inject Carton"}
        </button>
      </div>
    </div>
  );
}
