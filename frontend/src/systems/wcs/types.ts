export type TaskStatus = "queued" | "at_dock" | "picking" | "completed" | "exception";

export interface PickTask {
  id: string;
  order_id: number;
  order_line_id: number;
  product_id: number;
  product_sku: string;
  quantity: number;
  deadline: string;
  priority_score: number;
  station_id: string;
  status: TaskStatus;
  created_at: string;
  updated_at: string;
}

export interface StationQueue {
  station_id: string;
  tasks: PickTask[];
  queue_depth: number;
  amr_count: number;
  picks_per_hour: number;
}

export interface StationSummary {
  station_id: string;
  queue_depth: number;
  amr_count: number;
  picks_per_hour: number;
}

export interface CreateTaskRequest {
  order_id: number;
  order_line_id: number;
  product_id: number;
  product_sku: string;
  quantity: number;
  deadline: string;
}

export type CartonConveyorStatus =
  | "created"
  | "conveyed_to_station"
  | "picking"
  | "closed"
  | "sorted"
  | "dispatched";

export interface OutboundCarton {
  id: string;
  so_id: number;
  station_id: string;
  status: CartonConveyorStatus;
  task_ids: string[];
  created_at: string;
  sscc: string;
  ramp_id: number | null;
  carrier: string | null;
  closed_at: string | null;
  sorted_at: string | null;
  dispatched_at: string | null;
}

export interface DispatchRamp {
  ramp_id: number;
  carrier_affinity: string | null;
  carton_count: number;
  carton_ids: string[];
}
