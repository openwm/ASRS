import { useEffect, useRef, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import axios from "axios";
import type {
  ConveyorLayout,
  ConveyorCarton,
  ConveyorUpdateMessage,
  StationStatus,
  CloserStatus,
  RampStatus,
} from "../types";

const SIM_URL = import.meta.env.VITE_SIM_URL ?? "http://localhost:8001";
const SIM_WS = import.meta.env.VITE_SIM_WS ?? "ws://localhost:8001/ws";

export function useLayout() {
  return useQuery<ConveyorLayout>({
    queryKey: ["conveyor", "layout"],
    queryFn: async () => (await axios.get(`${SIM_URL}/layout`)).data,
    staleTime: Infinity,
    retry: 5,
    retryDelay: 2000,
  });
}

export interface ConveyorState {
  cartons: ConveyorCarton[];
  stations: StationStatus[];
  closers: CloserStatus[];
  ramps: RampStatus[];
}

export function useConveyorState(): ConveyorState {
  const [state, setState] = useState<ConveyorState>({
    cartons: [],
    stations: [],
    closers: [],
    ramps: [],
  });
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let cancelled = false;

    function connect() {
      if (cancelled) return;
      const ws = new WebSocket(SIM_WS);
      wsRef.current = ws;

      ws.onmessage = (ev) => {
        try {
          const msg: ConveyorUpdateMessage = JSON.parse(ev.data);
          if (msg.type === "conveyor_update") {
            setState({
              cartons: msg.cartons,
              stations: msg.stations,
              closers: msg.closers,
              ramps: msg.ramps,
            });
          }
        } catch {}
      };

      ws.onclose = () => {
        if (!cancelled) {
          setTimeout(connect, 2000);
        }
      };
    }

    connect();
    return () => {
      cancelled = true;
      wsRef.current?.close();
    };
  }, []);

  return state;
}

export function useDispatchCarton() {
  return useMutation({
    mutationFn: async (cartonId: string) =>
      (await axios.post(`${SIM_URL}/cartons/${cartonId}/dispatch`)).data,
  });
}
