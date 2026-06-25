import { useRamps, useDispatchRamp } from "./api";

const CARRIER_COLORS: Record<string, string> = {
  FedEx: "bg-blue-100 text-blue-700 border-blue-300",
  UPS: "bg-amber-100 text-amber-800 border-amber-300",
  DHL: "bg-red-100 text-red-700 border-red-300",
};

function RampCard({ rampId }: { rampId: number }) {
  const { data: ramps } = useRamps();
  const dispatch = useDispatchRamp(rampId);

  const ramp = ramps?.find((r) => r.ramp_id === rampId);
  const carrier = ramp?.carrier_affinity ?? null;
  const count = ramp?.carton_count ?? 0;

  const carrierClass =
    carrier && CARRIER_COLORS[carrier]
      ? CARRIER_COLORS[carrier]
      : "bg-slate-100 text-slate-600 border-slate-200";

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <span className="text-lg font-bold text-slate-800">Ramp {rampId}</span>
        {carrier && (
          <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${carrierClass}`}>
            {carrier}
          </span>
        )}
        {!carrier && (
          <span className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs text-slate-500">
            General
          </span>
        )}
      </div>

      <div className="text-3xl font-bold text-slate-700 text-center">
        {count}
        <span className="text-sm font-normal text-slate-400 ml-1">cartons</span>
      </div>

      <button
        onClick={() => dispatch.mutate()}
        disabled={dispatch.isPending || count === 0}
        className="w-full rounded bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed"
      >
        {dispatch.isPending ? "Dispatching…" : "Dispatch All"}
      </button>
    </div>
  );
}

export default function RampsOverview() {
  const { data: ramps, isLoading } = useRamps();

  const totalCartons = ramps?.reduce((n, r) => n + r.carton_count, 0) ?? 0;

  return (
    <div className="p-6">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-800">Dispatch Ramps</h1>
        <p className="text-slate-500 mt-1">
          {isLoading
            ? "Loading…"
            : `${totalCartons} carton${totalCartons !== 1 ? "s" : ""} across 10 ramps`}
        </p>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {Array.from({ length: 10 }, (_, i) => (
          <RampCard key={i + 1} rampId={i + 1} />
        ))}
      </div>
    </div>
  );
}
