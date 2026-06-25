export type ConveyorStatus = "traveling" | "waiting_pick" | "waiting_close" | "on_ramp";

export interface Waypoint {
  x: number;
  y: number;
}

export interface Segment {
  id: string;
  type: string;
  waypoints: Waypoint[];
  length: number;
  next_segments: string[];
  station_id: string | null;
  ramp_id: number | null;
}

export interface ConveyorLayout {
  viewbox_width: number;
  viewbox_height: number;
  segments: Record<string, Segment>;
  station_ids: string[];
  closer_ids: string[];
  ramp_ids: number[];
}

export interface ConveyorCarton {
  id: string;
  so_id: number;
  sscc: string;
  segment_id: string;
  position: number;
  status: ConveyorStatus;
  station_id: string;
  closer_id: string | null;
  ramp_id: number | null;
  carrier: string | null;
}

export interface StationStatus {
  id: string;
  status: "idle" | "waiting_pick";
  carton_id: string | null;
}

export interface CloserStatus {
  id: string;
  status: "idle" | "busy";
  carton_id: string | null;
}

export interface RampStatus {
  id: number;
  carton_count: number;
  carton_ids: string[];
}

export interface ConveyorUpdateMessage {
  type: "conveyor_update";
  cartons: ConveyorCarton[];
  stations: StationStatus[];
  closers: CloserStatus[];
  ramps: RampStatus[];
}
