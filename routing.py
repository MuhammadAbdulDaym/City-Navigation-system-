# routing.py

import heapq
import math
import random
from typing import Any, Dict, List, Optional, Tuple

import osmnx as ox

from config import TRAFFIC_SCHEDULE, MODE_CONFIG
from data_points import GAS_STATIONS
from db_utils import get_point_by_name
import graph_utils


def get_congestion_factor(minutes_from_midnight: float) -> float:
    hour = (minutes_from_midnight / 60) % 24
    for start, end, factor in TRAFFIC_SCHEDULE:
        if start <= end:
            if start <= hour < end:
                return factor
        else:
            if start <= hour or hour < end:
                return factor
    return 1.0


def get_dynamic_edge_data(edge, mode: str, current_time_min: float):
    hw_type = edge["type"]
    length = edge["length"]
    config = MODE_CONFIG[mode]

    if hw_type in config["forbidden"]:
        return float("inf"), "#000000", False

    base_speed = config["speeds"].get(hw_type, 30)
    traffic_level = get_congestion_factor(current_time_min)
    impact = config["traffic_impact"]

    effective_factor = traffic_level + (1 - traffic_level) * (1 - impact)
    effective_factor = max(0.1, min(1.0, effective_factor))

    random.seed(int(length) + int(current_time_min))
    effective_factor *= random.uniform(0.9, 1.1)
    effective_factor = max(0.1, min(1.0, effective_factor))

    final_speed = base_speed * effective_factor
    time_cost = (length / 1000) / final_speed * 60

    color = "#20c997"
    if effective_factor < 0.4:
        color = "#dc3545"
    elif effective_factor < 0.7:
        color = "#fd7e14"

    return time_cost, color, True


class PriorityQueue:
    def __init__(self):
        self.heap: List[Tuple[float, Any]] = []

    def push(self, item, priority: float):
        heapq.heappush(self.heap, (priority, item))

    def pop(self):
        return heapq.heappop(self.heap)[1]

    def empty(self) -> bool:
        return len(self.heap) == 0


def heuristic(u, v, mode: str, metric: str = "time") -> float:
    y1, x1 = graph_utils.node_coords[u]
    y2, x2 = graph_utils.node_coords[v]
    dist_km = math.sqrt((y1 - y2) ** 2 + (x1 - x2) ** 2) * 111
    if metric == "dist":
        return dist_km * 1000
    return (dist_km / (100 if mode == "car" else 60)) * 60


def run_search(
    start,
    end,
    mode: str,
    algo: str,
    start_time_min: float,
    penalty_edges=None,
    metric: str = "time",
):
    if penalty_edges is None:
        penalty_edges = []

    pq = PriorityQueue()
    pq.push(start, 0)
    came_from = {start: None}
    cost_so_far = {start: 0}
    time_so_far = {start: 0}

    while not pq.empty():
        current = pq.pop()
        if current == end:
            break

        current_clock = start_time_min + time_so_far.get(current, 0)

        if current in graph_utils.adj_list:
            for edge in graph_utils.adj_list[current]:
                neighbor = edge["neighbor"]
                edge_time, _, valid = get_dynamic_edge_data(
                    edge, mode, current_clock
                )
                if not valid:
                    continue

                edge_cost = edge["length"] if metric == "dist" else edge_time
                if (current, neighbor) in penalty_edges:
                    edge_cost *= 5.0

                new_cost = cost_so_far[current] + edge_cost
                if neighbor not in cost_so_far or new_cost < cost_so_far[neighbor]:
                    cost_so_far[neighbor] = new_cost
                    time_so_far[neighbor] = (
                        time_so_far[current] + edge_time
                    )
                    priority = new_cost
                    if algo == "astar":
                        priority += heuristic(neighbor, end, mode, metric)
                    pq.push(neighbor, priority)
                    came_from[neighbor] = current

    return reconstruct_path(came_from, start, end, mode, start_time_min)


def reconstruct_path(came_from, start, end, mode: str, start_time: float):
    if end not in came_from:
        return None
    nodes = []
    curr = end
    while curr is not None:
        nodes.append(curr)
        curr = came_from[curr]
    nodes.reverse()

    segments = []
    total_dist = 0.0
    total_time = 0.0
    curr_clock = start_time

    for i in range(len(nodes) - 1):
        u, v = nodes[i], nodes[i + 1]
        for e in graph_utils.adj_list[u]:
            if e["neighbor"] == v:
                time_cost, color, _ = get_dynamic_edge_data(
                    e, mode, curr_clock
                )
                total_dist += e["length"]
                total_time += time_cost
                curr_clock += time_cost
                segments.append(
                    {"coords": [graph_utils.node_coords[u], graph_utils.node_coords[v]], "color": color}
                )
                break

    return {
        "segments": segments,
        "simple_path": nodes,
        "time": math.ceil(total_time),
        "dist": round(total_dist / 1000, 1),
        "arrival_clock": curr_clock,
    }


def get_lat_lon(stop):
    if isinstance(stop, dict):
        return stop["lat"], stop["lon"]
    return get_point_by_name(stop)


def find_nearest_node(lat, lon):
    if lat is None or lon is None:
        return None
    return ox.distance.nearest_nodes(graph_utils.G, lon, lat)


def calculate_route_manager(stops, algo, fuel_params, mode, start_time_str):
    h, m = map(int, start_time_str.split(":"))
    current_time_min = h * 60 + m
    metric = "dist" if algo == "dijkstra" else "time"

    fuel_alert = False
    stop_added = None

    # -------- FUEL LOGIC --------
    if fuel_params is not None:
        try:
            avg_raw = str(fuel_params.get("avg", "")).strip()
            curr_raw = str(fuel_params.get("curr", "")).strip()

            if avg_raw != "" and curr_raw != "":
                avg_kpl = float(avg_raw)
                curr_liters = float(curr_raw)

                if avg_kpl > 0 and curr_liters >= 0:
                    max_range_km = avg_kpl * curr_liters

                    total_est_dist = 0.0
                    for i in range(len(stops) - 1):
                        p1 = get_lat_lon(stops[i])
                        p2 = get_lat_lon(stops[i + 1])
                        if p1 is None or p2 is None:
                            continue
                        dist_km = (
                            math.dist(p1, p2) * 111 * 1.3
                        )  # rough road factor
                        total_est_dist += dist_km

                    if total_est_dist > max_range_km:
                        fuel_alert = True
                        s_lat, s_lon = get_lat_lon(stops[0])

                        if GAS_STATIONS:
                            best_st_name = min(
                                GAS_STATIONS.keys(),
                                key=lambda k: math.dist(
                                    (s_lat, s_lon), GAS_STATIONS[k]
                                ),
                            )
                            stops.insert(1, best_st_name)
                            stop_added = best_st_name
                            print(
                                f"⛽ Low Fuel! Rerouting via {best_st_name}"
                            )
                        else:
                            print("⚠️ Gas stations dict is empty.")
        except Exception as e:
            print(f"Fuel Logic Error: {e}")

    # -------- ROUTING --------
    if len(stops) == 2:
        s_n = find_nearest_node(*get_lat_lon(stops[0]))
        e_n = find_nearest_node(*get_lat_lon(stops[1]))

        res1 = run_search(s_n, e_n, mode, algo, current_time_min, metric=metric)
        if not res1:
            return {"error": "No path found"}

        path_edges = [
            (res1["simple_path"][i], res1["simple_path"][i + 1])
            for i in range(len(res1["simple_path"]) - 1)
        ]
        res2 = run_search(
            s_n,
            e_n,
            mode,
            algo,
            current_time_min,
            penalty_edges=path_edges,
            metric=metric,
        )

        routes = [{**res1, "type": "Primary"}]
        if res2 and res2["simple_path"] != res1["simple_path"]:
            routes.append({**res2, "type": "Alternative"})

        return {
            "mode": "alternatives",
            "routes": routes,
            "fuel_alert": fuel_alert,
            "fuel_stop": stop_added,
        }

    # multi-stop
    all_segs = []
    tt, td = 0, 0

    final_stops_list = []
    for s in stops:
        if isinstance(s, str):
            lat, lon = get_lat_lon(s)
            final_stops_list.append({"name": s, "lat": lat, "lon": lon})
        else:
            final_stops_list.append(s)

    for i in range(len(stops) - 1):
        coords1 = get_lat_lon(stops[i])
        coords2 = get_lat_lon(stops[i + 1])
        s_n = find_nearest_node(*coords1)
        e_n = find_nearest_node(*coords2)

        res = run_search(s_n, e_n, mode, algo, current_time_min, metric=metric)
        if res:
            all_segs.extend(res["segments"])
            tt += res["time"]
            td += res["dist"]
            current_time_min = res["arrival_clock"] + 5  # stopover

    return {
        "mode": "multistop",
        "segments": all_segs,
        "ordered_stops": final_stops_list,
        "time": tt,
        "dist": round(td, 1),
        "fuel_alert": fuel_alert,
        "fuel_stop": stop_added,
    }
