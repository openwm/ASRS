import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useLayout, useConveyorState } from "./hooks/useConveyor";
import ConveyorMap from "./components/ConveyorMap";
import CartonPanel from "./components/CartonPanel";
import RampPanel from "./components/RampPanel";

const qc = new QueryClient();

function App() {
  return (
    <QueryClientProvider client={qc}>
      <SimulatorApp />
    </QueryClientProvider>
  );
}

function SimulatorApp() {
  const { data: layout, isLoading, isError } = useLayout();
  const { cartons, stations, closers, ramps } = useConveyorState();

  return (
    <div className="flex flex-col h-screen bg-slate-100">
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-3 bg-white border-b border-slate-200 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="text-xl font-bold text-slate-800">Conveyor Simulator</span>
          <span className="text-slate-400 text-sm">|</span>
          <span className="text-sm text-slate-500">OpenWM – Auto Packing &amp; Sorting</span>
        </div>
        <div className="flex items-center gap-4 text-sm text-slate-500">
          <span>
            <span className="font-semibold text-indigo-600">{cartons.length}</span> cartons in system
          </span>
          <span>
            <span className="font-semibold text-green-600">
              {ramps.reduce((n, r) => n + r.carton_count, 0)}
            </span>{" "}
            on ramps
          </span>
        </div>
      </header>

      {/* Body */}
      <div className="flex flex-1 overflow-hidden">
        {/* Map area */}
        <main className="flex-1 p-4 overflow-hidden">
          {isLoading && (
            <div className="flex h-full items-center justify-center text-slate-400">
              Loading layout…
            </div>
          )}
          {isError && (
            <div className="flex h-full items-center justify-center text-red-400">
              Could not connect to simulator (http://localhost:8001)
            </div>
          )}
          {layout && (
            <div className="h-full rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
              <ConveyorMap layout={layout} cartons={cartons} />
            </div>
          )}
        </main>

        {/* Sidebar */}
        <aside className="w-72 flex flex-col gap-4 p-4 overflow-y-auto border-l border-slate-200 bg-white">
          <CartonPanel cartons={cartons} />
          <hr className="border-slate-100" />
          <RampPanel ramps={ramps} />
        </aside>
      </div>
    </div>
  );
}

export default App;
