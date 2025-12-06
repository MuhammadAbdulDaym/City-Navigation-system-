"""ADDED NEAREST RESTAURANTS/HOTELS/ATMS FUNCTIONALITY"""



import sqlite3
import heapq
import math
import os
import pickle
import random
import copy
import time
from flask import Flask, jsonify, request, render_template_string
from flask_cors import CORS
import osmnx as ox

app = Flask(__name__)
CORS(app)

# ==========================================
# 1. CONFIGURATION & DATA
# ==========================================

CACHE_FILE = "islamabad_full_v9.pkl"
DB_FILE = "points.db"


# POIs = {
#     'Zero Point': (33.6938, 73.0652),
#     'Blue Area (Saudi Pak)': (33.7133, 73.0619),
#     'The Centaurus Mall': (33.7076, 73.0501),
#     'F-6 Markaz': (33.7303, 73.0673),
#     'F-7 Markaz': (33.7208, 73.0556),
#     'F-10 Markaz': (33.6946, 73.0163),
#     'G-9 Markaz': (33.6934, 73.0336),
#     'I-8 Markaz': (33.6677, 73.0752),
#     'Faisal Mosque': (33.7299, 73.0384),
#     'Pakistan Monument': (33.6934, 73.0683),
#     'Lake View Park': (33.7027, 73.1261),
#     'Serena Hotel': (33.7236, 73.0970),
#     'Rawal Lake Deck': (33.7000, 73.1200),
#     'NUST (H-12)': (33.6456, 72.9903),
#     'Golra Mor': (33.6268, 72.9708),
#     'Faizabad Interchange': (33.6615, 73.0845),
# }

# GAS_STATIONS = {
#     'Shell F-6': (33.7310, 73.0680), 'PSO Blue Area': (33.7140, 73.0600),
#     'Total F-10': (33.6930, 73.0150), 'Attock I-8': (33.6660, 73.0740),
#     'Shell Golra': (33.6280, 72.9720), 'PSO Faizabad': (33.6620, 73.0830),
#     'Total Zero Point': (33.6950, 73.0640)
# }

# RESTAURANTS = {
#     'Savour Foods Blue Area': (33.7144, 73.0645), 'Monal Restaurant': (33.7439, 73.0560),
#     'Cheezious F-7': (33.7226, 73.0561), 'Tandoori F-10': (33.6933, 73.0132),
#     'KFC F-6': (33.7297, 73.0660), 'McDonalds F-9': (33.7118, 73.0375),
#     'Habibi I-8': (33.6685, 73.0765), 'Asian Wok G-9': (33.6925, 73.0340)
# }

# ATMS = {
#     'HBL F-7 Markaz': (33.7215, 73.0543), 'MCB I-8 Markaz': (33.6680, 73.0760),
#     'Meezan Bank F-10': (33.6942, 73.0155), 'Allied Bank Blue Area': (33.7088, 73.0592),
#     'Bank Alfalah G-9': (33.6930, 73.0330), 'Standard Chartered F-6': (33.7312, 73.0665)
# }

# HOTELS = {
#     'Marriott Hotel': (33.7335, 73.0863), 'Islamabad Serena': (33.7236, 73.0970),
#     'Ramada Islamabad': (33.6923, 73.1165), 'Islamabad Hotel': (33.7042, 73.0805),
#     'Centaurus Hotel': (33.7076, 73.0501), 'Best Western': (33.6980, 73.1100)
# }

TRAFFIC_SCHEDULE = [
    (7, 9, 0.4), (9, 12, 0.8), (12, 14, 0.9), (14, 16, 0.7),
    (16, 19, 0.3), (19, 21, 0.6), (21, 24, 1.0), (0, 7, 1.0)
]

MODE_CONFIG = {
    'car': {
        'speeds': {'motorway': 100, 'trunk': 80, 'primary': 60, 'secondary': 45, 'tertiary': 35, 'residential': 30},
        'forbidden': [], 'traffic_impact': 1.0 
    },
    'bike': {
        'speeds': {'motorway': 0, 'trunk': 60, 'primary': 50, 'secondary': 40, 'tertiary': 35, 'residential': 30},
        'forbidden': ['motorway', 'motorway_link'], 'traffic_impact': 0.3 
    }
}


# ==========================================
# DB HELPERS (SQLite)
# ==========================================

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row  # so we can access by column name
    return conn

def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    # 1) Create table if it doesn't exist
    cur.execute("""
        CREATE TABLE IF NOT EXISTS locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            lat REAL,
            lon REAL,
            category TEXT
        )
    """)

    # 2) Check if already seeded
    cur.execute("SELECT COUNT(*) AS c FROM locations")
    count = cur.fetchone()["c"]
    if count == 0:
        print("🌱 Seeding locations table from hardcoded dicts...")

        def insert_dict(data_dict, category):
            for name, (lat, lon) in data_dict.items():
                cur.execute(
                    "INSERT OR IGNORE INTO locations (name, lat, lon, category) VALUES (?, ?, ?, ?)",
                    (name, lat, lon, category)
                )

        insert_dict(POIs, "poi")
        insert_dict(GAS_STATIONS, "gas")
        insert_dict(RESTAURANTS, "restaurant")
        insert_dict(ATMS, "atm")
        insert_dict(HOTELS, "hotel")

        conn.commit()
        print("✅ Locations seeded into DB.")
    else:
        print(f"✅ Locations table already has {count} rows.")

    conn.close()

def get_point_by_name(name):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT lat, lon FROM locations WHERE name = ?", (name,))
    row = cur.fetchone()
    conn.close()
    if row:
        return (row["lat"], row["lon"])
    return None

def get_points_by_category(category):
    """Return list of rows with given category."""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT name, lat, lon FROM locations WHERE category = ?", (category,))
    rows = cur.fetchall()
    conn.close()
    return rows


# ==========================================
# 2. GRAPH LOADING
# ==========================================

adj_list = {}
node_coords = {}
G = None

def load_graph():
    global G, adj_list, node_coords
    
    if os.path.exists(CACHE_FILE):
        print(f"📦 Found cache: {CACHE_FILE}. Loading...")
        with open(CACHE_FILE, 'rb') as f:
            data = pickle.load(f)
            G = data['G']
            adj_list = data['adj_list']
            node_coords = data['node_coords']
        print("✅ Map Loaded!")
        return

    print("⏳ Downloading Map... (Takes ~60s)")
    G = ox.graph_from_point((33.6938, 73.0652), dist=14000, network_type='drive')
    
    print("⚙️ Processing Data...")
    for u, v, data in G.edges(data=True):
        if u not in adj_list: adj_list[u] = []
        if v not in adj_list: adj_list[v] = []
        
        if u not in node_coords: node_coords[u] = (G.nodes[u]['y'], G.nodes[u]['x'])
        if v not in node_coords: node_coords[v] = (G.nodes[v]['y'], G.nodes[v]['x'])
        
        length = data.get('length', 50)
        hw_type = data.get('highway', 'unclassified')
        if isinstance(hw_type, list): hw_type = hw_type[0]
            
        adj_list[u].append({
            'neighbor': v, 'length': length, 'type': hw_type
        })
        
    with open(CACHE_FILE, 'wb') as f:
        pickle.dump({'G': G, 'adj_list': adj_list, 'node_coords': node_coords}, f)
    print("✅ System Ready!")

init_db()
load_graph()

# ==========================================
# 3. CORE LOGIC
# ==========================================

def get_congestion_factor(minutes_from_midnight):
    hour = (minutes_from_midnight / 60) % 24
    for start, end, factor in TRAFFIC_SCHEDULE:
        if start <= end:
            if start <= hour < end: return factor
        else: 
            if start <= hour or hour < end: return factor
    return 1.0

def get_dynamic_edge_data(edge, mode, current_time_min):
    hw_type = edge['type']
    length = edge['length']
    config = MODE_CONFIG[mode]
    
    if hw_type in config['forbidden']:
        return float('inf'), '#000000', False

    base_speed = config['speeds'].get(hw_type, 30)
    traffic_level = get_congestion_factor(current_time_min) 
    impact = config['traffic_impact']
    
    effective_factor = traffic_level + (1 - traffic_level) * (1 - impact)
    effective_factor = max(0.1, min(1.0, effective_factor))
    
    random.seed(int(length) + int(current_time_min))
    effective_factor *= random.uniform(0.9, 1.1)
    effective_factor = max(0.1, min(1.0, effective_factor))

    final_speed = base_speed * effective_factor
    time_cost = (length / 1000) / final_speed * 60 
    
    color = '#20c997' 
    if effective_factor < 0.4: color = '#dc3545' 
    elif effective_factor < 0.7: color = '#fd7e14' 
    
    return time_cost, color, True

class PriorityQueue:
    def __init__(self): self.heap = []
    def push(self, item, priority): heapq.heappush(self.heap, (priority, item))
    def pop(self): return heapq.heappop(self.heap)[1]
    def empty(self): return len(self.heap) == 0

def heuristic(u, v, mode, metric='time'):
    y1, x1 = node_coords[u]
    y2, x2 = node_coords[v]
    dist_km = math.sqrt((y1-y2)**2 + (x1-x2)**2) * 111
    if metric == 'dist': return dist_km * 1000
    return (dist_km / (100 if mode == 'car' else 60)) * 60

def run_search(start, end, mode, algo, start_time_min, penalty_edges=None, metric='time'):
    if penalty_edges is None: penalty_edges = []
    pq = PriorityQueue()
    pq.push(start, 0)
    came_from = {start: None}
    cost_so_far = {start: 0}
    time_so_far = {start: 0}
    
    while not pq.empty():
        current = pq.pop()
        if current == end: break
        
        current_clock = start_time_min + time_so_far.get(current, 0)
        
        if current in adj_list:
            for edge in adj_list[current]:
                neighbor = edge['neighbor']
                edge_time, _, valid = get_dynamic_edge_data(edge, mode, current_clock)
                if not valid: continue
                
                edge_cost = edge['length'] if metric == 'dist' else edge_time
                if (current, neighbor) in penalty_edges: edge_cost *= 5.0 
                
                new_cost = cost_so_far[current] + edge_cost
                if neighbor not in cost_so_far or new_cost < cost_so_far[neighbor]:
                    cost_so_far[neighbor] = new_cost
                    time_so_far[neighbor] = time_so_far[current] + edge_time
                    priority = new_cost
                    if algo == 'astar': priority += heuristic(neighbor, end, mode, metric)
                    pq.push(neighbor, priority)
                    came_from[neighbor] = current
                    
    return reconstruct_path(came_from, start, end, mode, start_time_min)

def reconstruct_path(came_from, start, end, mode, start_time):
    if end not in came_from: return None
    nodes = []
    curr = end
    while curr is not None:
        nodes.append(curr)
        curr = came_from[curr]
    nodes.reverse()
    
    segments = []
    total_dist = 0
    total_time = 0
    curr_clock = start_time
    
    for i in range(len(nodes) - 1):
        u, v = nodes[i], nodes[i+1]
        for e in adj_list[u]:
            if e['neighbor'] == v:
                time_cost, color, _ = get_dynamic_edge_data(e, mode, curr_clock)
                total_dist += e['length']
                total_time += time_cost
                curr_clock += time_cost
                segments.append({'coords': [node_coords[u], node_coords[v]], 'color': color})
                break
            
    return {'segments': segments, 'simple_path': nodes, 'time': math.ceil(total_time), 'dist': round(total_dist/1000, 1), 'arrival_clock': curr_clock}

def get_lat_lon(stop):
    # If route manager passed raw coords dict, keep that behavior
    if isinstance(stop, dict):
        return stop['lat'], stop['lon']

    # Otherwise look up by name in DB
    res = get_point_by_name(stop)
    return res  # (lat, lon) or None


def find_nearest_node(lat, lon):
    return ox.distance.nearest_nodes(G, lon, lat)

def calculate_route_manager(stops, algo, fuel_params, mode, start_time_str):
    h, m = map(int, start_time_str.split(':'))
    current_time_min = h * 60 + m
    metric = 'dist' if algo == 'dijkstra' else 'time'
    fuel_alert = False
    stop_added = None
    
    if fuel_params and fuel_params.get('avg') and fuel_params.get('curr'):
        try:
            max_range = float(fuel_params['avg']) * float(fuel_params['curr'])
            total_est = 0
            for i in range(len(stops) - 1):
                s, e = find_nearest_node(*get_lat_lon(stops[i])), find_nearest_node(*get_lat_lon(stops[i+1]))
                res = run_search(s, e, 'car', 'dijkstra', current_time_min, metric='dist')
                if res: total_est += res['dist']
            
            if total_est > max_range:
                fuel_alert = True
                s_lat, s_lon = get_lat_lon(stops[0])
                best_st = min(GAS_STATIONS.keys(), key=lambda k: math.dist((s_lat,s_lon), GAS_STATIONS[k]))
                
                # Critical check
                to_st_res = run_search(find_nearest_node(s_lat,s_lon), find_nearest_node(*GAS_STATIONS[best_st]), 'car', 'dijkstra', current_time_min, metric='dist')
                if not to_st_res or to_st_res['dist'] > max_range:
                    return {'error': f"CRITICAL: Cannot reach nearest station ({best_st})!"}
                
                stops.insert(1, best_st)
                stop_added = best_st
        except Exception: pass 

    if len(stops) == 2:
        s_n, e_n = find_nearest_node(*get_lat_lon(stops[0])), find_nearest_node(*get_lat_lon(stops[1]))
        res1 = run_search(s_n, e_n, mode, algo, current_time_min, metric=metric)
        if not res1: return {'error': 'No path found'}
        
        path_edges = [(res1['simple_path'][i], res1['simple_path'][i+1]) for i in range(len(res1['simple_path'])-1)]
        res2 = run_search(s_n, e_n, mode, algo, current_time_min, penalty_edges=path_edges, metric=metric)
        
        routes = [{**res1, 'type': 'Primary'}]
        if res2 and res2['simple_path'] != res1['simple_path']: routes.append({**res2, 'type': 'Alternative'})
        return {'mode': 'alternatives', 'routes': routes, 'fuel_alert': fuel_alert, 'fuel_stop': stop_added}

    else:
        all_segs = []
        tt, td = 0, 0
        for i in range(len(stops) - 1):
            s_n, e_n = find_nearest_node(*get_lat_lon(stops[i])), find_nearest_node(*get_lat_lon(stops[i+1]))
            res = run_search(s_n, e_n, mode, algo, current_time_min, metric=metric)
            if res:
                all_segs.extend(res['segments'])
                tt += res['time']; td += res['dist']; current_time_min = res['arrival_clock'] + 5
        return {'mode': 'multistop', 'segments': all_segs, 'ordered_stops': stops, 'time': tt, 'dist': round(td, 1), 'fuel_alert': fuel_alert, 'fuel_stop': stop_added}

# ==========================================
# 4. API
# ==========================================

@app.route('/traffic', methods=['GET'])
def get_traffic_data():
    time_str = request.args.get('time', '08:00')
    h, m = map(int, time_str.split(':'))
    mins = h * 60 + m
    traffic_lines = []
    count = 0
    for u in adj_list:
        count += 1
        if count % 3 != 0: continue
        for e in adj_list[u]:
            if e['type'] in ['motorway', 'trunk', 'primary', 'secondary']:
                _, color, _ = get_dynamic_edge_data(e, 'car', mins)
                traffic_lines.append({'coords': [node_coords[u], node_coords[e['neighbor']]], 'color': color})
    return jsonify(traffic_lines)

@app.route('/route', methods=['POST'])
def get_route():
    data = request.json
    return jsonify(calculate_route_manager(
        data.get('stops', []), data.get('algo', 'astar'), data.get('fuel_params'),
        data.get('mode', 'car'), data.get('time', '08:00')
    ))
@app.route('/nearest', methods=['POST'])
def get_nearest():
    data = request.json
    lat = float(data['lat'])
    lon = float(data['lon'])
    category = data['category']  # 'restaurant' | 'atm' | 'hotel'

    # DB category is the same string we're using here
    rows = get_points_by_category(category)

    results = []
    for row in rows:
        name = row["name"]
        plat = row["lat"]
        plon = row["lon"]
        # rough distance in degrees (we convert to km in frontend already)
        dist = math.sqrt((lat - plat) ** 2 + (lon - plon) ** 2)
        results.append({
            'name': name,
            'lat': plat,
            'lon': plon,
            'dist': dist
        })

    results.sort(key=lambda x: x['dist'])
    return jsonify(results[:3])

@app.route('/')
def home():
    if not adj_list:
        return "<h3>⏳ Downloading Map... Refresh in 30s.</h3>"

    # Get POIs and gas stations from DB
    poi_rows = get_points_by_category("poi")
    gas_rows = get_points_by_category("gas")

    # Convert rows -> dicts like before, so the template/JS don't break
    pois_dict = {row["name"]: (row["lat"], row["lon"]) for row in poi_rows}
    gas_dict = {row["name"]: (row["lat"], row["lon"]) for row in gas_rows}

    return render_template_string(HTML_UI, pois=pois_dict, gas_stations=gas_dict)


# ==========================================
# 5. FRONTEND
# ==========================================

HTML_UI = """
<!DOCTYPE html>
<html>
<head>
    <title>Islamabad Smart Nav + Traffic</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    
    <style>
        :root { --sidebar-bg: #212529; --accent-blue: #0d6efd; --accent-green: #00e676; --input-bg: #2c3034; }
        body { margin: 0; padding: 0; height: 100vh; font-family: 'Segoe UI', sans-serif; overflow: hidden; background: #e9ecef; }
        #map { position: absolute; top: 0; left: 0; width: 100%; height: 100%; z-index: 1; }
        
        .sidebar { position: absolute; top: 20px; left: 20px; width: 380px; background: rgba(33, 37, 41, 0.95); color: #fff; border-radius: 12px; z-index: 1000; box-shadow: 0 15px 40px rgba(0,0,0,0.6); display: flex; flex-direction: column; max-height: 90vh; border: 1px solid rgba(255,255,255,0.1); backdrop-filter: blur(10px); }
        .header { padding: 15px 20px; border-bottom: 1px solid #495057; }
        .content { padding: 0; overflow-y: auto; }
        .nav-link { color: #adb5bd; padding: 12px; }
        .nav-link.active { color: var(--accent-blue); border-bottom: 2px solid var(--accent-blue); }
        .tab-content { padding: 20px; }
        
        .form-control, .form-select { background-color: var(--input-bg); border: 1px solid #495057; color: #fff !important; }
        .form-control:focus { background-color: var(--input-bg); color: #fff; border-color: var(--accent-blue); box-shadow: none; }
        
        .btn-algo { width: 100%; padding: 10px; border-radius: 8px; margin-top: 10px; background: var(--input-bg); color: white; border: 1px solid #495057; transition:0.2s; }
        .btn-algo:hover { border-color: var(--accent-blue); }
        .btn-algo.active { background: var(--accent-blue); border-color: var(--accent-blue); }
        
        .stop-row { background: rgba(0,0,0,0.2); padding: 8px; border-radius: 6px; margin-bottom: 8px; display: flex; align-items: center; gap: 8px; }
        
        /* Map Controls */
        .map-controls { position: absolute; top: 20px; right: 20px; z-index: 1000; display: flex; flex-direction: column; gap: 8px; }
        .map-btn { width: 40px; height: 40px; border-radius: 8px; background: var(--sidebar-bg); border: 1px solid #495057; color: white; display: flex; align-items: center; justify-content: center; cursor: pointer; }
        .map-btn:hover { background: var(--accent-blue); }
        .map-btn.active { background: var(--accent-green); border-color: var(--accent-green); }

        /* Nearest Buttons */
        .nearest-controls { 
            position: absolute; top: 20px; left: 50%; transform: translateX(-50%); 
            z-index: 1000; display: flex; gap: 10px; 
            background: rgba(33, 37, 41, 0.9); padding: 8px; border-radius: 50px;
            border: 1px solid rgba(255,255,255,0.2);
        }
        .nearest-btn {
            border: none; background: transparent; color: white; 
            font-size: 0.9rem; padding: 5px 15px; border-radius: 20px; 
            cursor: pointer; transition: 0.2s; display: flex; align-items: center; gap: 5px;
        }
        .nearest-btn:hover { background: rgba(255,255,255,0.1); }
        .nearest-btn.active { background: var(--accent-blue); color: white; font-weight: bold; }
        
        .result-box { background: rgba(13, 110, 253, 0.2); border: 1px solid var(--accent-blue); padding: 15px; border-radius: 8px; text-align: center; margin-top: 15px; }
        
        /* Markers */
        .custom-div-icon {
            background-color: #212529; border: 2px solid white; border-radius: 50%;
            text-align: center; color: white; font-weight: bold; line-height: 26px;
        }
    </style>
</head>
<body>

    <div id="map"></div>
    
    <div class="nearest-controls">
        <button class="nearest-btn" id="btn-restaurant" onclick="toggleNearest('restaurant')"><i class="fas fa-utensils"></i> Restaurants</button>
        <button class="nearest-btn" id="btn-atm" onclick="toggleNearest('atm')"><i class="fas fa-money-bill-wave"></i> ATMs</button>
        <button class="nearest-btn" id="btn-hotel" onclick="toggleNearest('hotel')"><i class="fas fa-bed"></i> Hotels</button>
    </div>

    <div class="map-controls">
        <div class="map-btn" id="btn-pick-start" onclick="setPickMode('start')" title="Set Start"><i class="fas fa-location-arrow"></i></div>
        <div class="map-btn" id="btn-pick-end" onclick="setPickMode('end')" title="Set End"><i class="fas fa-flag-checkered"></i></div>
        <div class="map-btn" id="btn-pick-stop" onclick="setPickMode('stop')" title="Add Stop"><i class="fas fa-plus"></i></div>
    </div>

    <div class="sidebar">
        <div class="header d-flex align-items-center gap-2">
            <i class="fas fa-route text-primary fa-lg"></i>
            <h5 class="m-0 fw-bold text-white">Islamabad Nav</h5>
        </div>
        
        <ul class="nav nav-tabs nav-fill" id="myTab" role="tablist">
            <li class="nav-item"><button class="nav-link active" data-bs-toggle="tab" data-bs-target="#route">📍 Route</button></li>
            <li class="nav-item"><button class="nav-link" data-bs-toggle="tab" data-bs-target="#options">⚙️ Options</button></li>
        </ul>

        <div class="content">
            <div class="tab-content">
                <div class="tab-pane fade show active" id="route">
                    <datalist id="locations">
                        {% for name in pois %}<option value="{{ name }}">{% endfor %}
                    </datalist>

                    <div id="stops-container">
                        <div class="stop-row">
                            <i class="fas fa-location-arrow text-success"></i>
                            <input class="form-control form-control-sm stop-input" id="input-start" list="locations" placeholder="Current Location" onchange="updateMarkerFromInput(this, 'start')">
                        </div>
                        <div class="stop-row">
                            <i class="fas fa-flag-checkered text-danger"></i>
                            <input class="form-control form-control-sm stop-input" id="input-end" list="locations" placeholder="Destination" onchange="updateMarkerFromInput(this, 'end')">
                        </div>
                    </div>
                    
                    <button onclick="addStopUI()" class="btn btn-sm btn-outline-secondary w-100 mb-3 text-light border-light"><i class="fas fa-plus"></i> Add Stop</button>

                    <div class="mb-3">
                        <small class="text-white fw-bold">DEPARTURE TIME: <span id="time-display" class="text-info">08:00</span></small>
                        <input type="range" class="form-range mt-1" id="time-slider" min="0" max="1439" value="480" oninput="updateTimeUI()" onchange="handleTimeChange()">
                    </div>

                    <div class="d-flex gap-2">
                        <button onclick="calculate('dijkstra')" class="btn-algo active">Shortest Distance</button>
                        <button onclick="calculate('astar')" class="btn-algo">Fastest Time</button>
                    </div>

                    <div id="result" style="display:none"></div>
                </div>

                <div class="tab-pane fade" id="options">
                    <label class="small text-white fw-bold mb-2">MODE</label>
                    <div class="d-flex gap-2 mb-3">
                        <div class="form-check"><input class="form-check-input" type="radio" name="mode" id="car" value="car" checked><label class="form-check-label text-white" for="car">Car</label></div>
                        <div class="form-check"><input class="form-check-input" type="radio" name="mode" id="bike" value="bike"><label class="form-check-label text-white" for="bike">Bike</label></div>
                    </div>
                    <div class="form-check form-switch bg-dark p-2 rounded border border-secondary mb-3">
                        <input class="form-check-input ms-0 me-2" type="checkbox" id="trafficToggle" onchange="toggleTraffic()">
                        <label class="form-check-label text-white" for="trafficToggle">Show Traffic Layer</label>
                    </div>
                    <label class="small text-white fw-bold mb-2">FUEL (OPTIONAL)</label>
                    <div class="input-group input-group-sm mb-2"><span class="input-group-text">Avg</span><input type="number" id="fuel-avg" class="form-control" placeholder="km/l"></div>
                    <div class="input-group input-group-sm"><span class="input-group-text">Vol</span><input type="number" id="fuel-curr" class="form-control" placeholder="Liters"></div>
                </div>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    
    <script>
        let map = L.map('map').setView([33.6938, 73.0652], 12);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { 
            attribution: '&copy; OpenStreetMap contributors'
        }).addTo(map);

        let mapLayers = []; // Route lines and markers
        let trafficLayer = L.layerGroup().addTo(map);
        let nearestLayer = L.layerGroup().addTo(map);
        let userInputMarkers = {}; // Stores markers created by typing in inputs
        
        let poiData = {{ pois | tojson }};
        Object.assign(poiData, {{ gas_stations | tojson }});
        
        let currentRoutes = [];
        let activeNearest = null;

        function updateTimeUI() {
            let val = document.getElementById('time-slider').value;
            let h = Math.floor(val / 60), m = val % 60;
            let str = `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}`;
            document.getElementById('time-display').innerText = str;
            return str;
        }

        async function handleTimeChange() {
            if(document.getElementById('trafficToggle').checked) await fetchTrafficLayer();
            if(document.getElementById('result').style.display !== 'none') calculate(document.querySelector('.btn-algo.active').innerText.includes('Distance') ? 'dijkstra' : 'astar');
        }

        async function fetchTrafficLayer() {
            let res = await fetch(`/traffic?time=${updateTimeUI()}`);
            let lines = await res.json();
            trafficLayer.clearLayers();
            lines.forEach(l => L.polyline(l.coords, {color: l.color, weight: 2, opacity: 0.5}).addTo(trafficLayer));
        }
        function toggleTraffic() { document.getElementById('trafficToggle').checked ? fetchTrafficLayer() : trafficLayer.clearLayers(); }

        // --- NEW INPUT HANDLER ---
        function updateMarkerFromInput(input, type) {
            let name = input.value;
            if(!name || !poiData[name]) return;

            // Clear old route if start changes
            if (type === 'start') {
                mapLayers.forEach(l => map.removeLayer(l));
                mapLayers = [];
                document.getElementById('result').style.display = 'none';
                nearestLayer.clearLayers();
            }

            // Remove existing marker for this SPECIFIC input if exists
            if (userInputMarkers[type]) map.removeLayer(userInputMarkers[type]);

            // Add new marker
            let latlng = poiData[name];
            let color = type === 'start' ? '#198754' : (type === 'end' ? '#dc3545' : '#fd7e14');
            let label = type === 'start' ? 'S' : (type === 'end' ? 'E' : 'X');
            
            let icon = L.divIcon({
                className: 'custom-div-icon',
                html: `<div style="background:${color};width:100%;height:100%;border-radius:50%">${label}</div>`,
                iconSize: [30, 30]
            });

            let m = L.marker(latlng, {icon: icon}).addTo(map).bindPopup(name);
            userInputMarkers[type] = m;
            
            map.flyTo(latlng, 14);
        }

        async function toggleNearest(category) {
            document.querySelectorAll('.nearest-btn').forEach(b => b.classList.remove('active'));
            nearestLayer.clearLayers();
            
            if (activeNearest === category) {
                activeNearest = null;
                return;
            }
            
            let startName = document.getElementById('input-start').value;
            if (!startName || !poiData[startName]) {
                alert("Please set a valid 'Current Location' first!");
                return;
            }
            let startCoords = poiData[startName];

            document.getElementById('btn-' + category).classList.add('active');
            activeNearest = category;

            try {
                let res = await fetch('/nearest', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({lat: startCoords[0], lon: startCoords[1], category: category})
                });
                let items = await res.json();
                
                let iconClass = category === 'restaurant' ? 'fa-utensils' : (category === 'atm' ? 'fa-money-bill-wave' : 'fa-bed');
                let color = category === 'restaurant' ? '#fd7e14' : (category === 'atm' ? '#198754' : '#6610f2');
                
                items.forEach(item => {
                    let html = `<div style="background:${color};width:36px;height:36px;border-radius:50%;border:2px solid white;display:flex;justify-content:center;align-items:center;box-shadow:0 5px 15px rgba(0,0,0,0.3)">
                                    <i class="fas ${iconClass} text-white"></i>
                                </div>`;
                    
                    let marker = L.marker([item.lat, item.lon], {
                        icon: L.divIcon({className: '', html: html, iconSize:[36,36]})
                    }).addTo(nearestLayer);
                    
                    marker.bindPopup(`<b>${item.name}</b><br>Distance: ${(item.dist*111).toFixed(1)} km<br><button onclick="routeToNearest('${item.name}', ${item.lat}, ${item.lon})" class="btn btn-sm btn-primary w-100 mt-2">Go Here</button>`);
                });
                
            } catch(e) { console.error(e); }
        }

        function routeToNearest(name, lat, lon) {
            poiData[name] = [lat, lon];
            document.getElementById('input-end').value = name;
            updateMarkerFromInput(document.getElementById('input-end'), 'end');
            map.closePopup();
            calculate('astar');
        }

        let pickMode = null;
        function setPickMode(mode) {
            pickMode = mode;
            document.querySelectorAll('.map-btn').forEach(b => b.classList.remove('active'));
            if(mode) document.getElementById('btn-pick-' + mode).classList.add('active');
            map.getContainer().style.cursor = mode ? 'crosshair' : '';
        }
        
        map.on('click', function(e) {
            if (!pickMode) return;
            
            let name;
            let input;
            let type;

            if (pickMode === 'start') {
                name = "Current Location (Map)";
                input = document.getElementById('input-start');
                type = 'start';
            } else if (pickMode === 'end') {
                name = "Destination (Map)";
                input = document.getElementById('input-end');
                type = 'end';
            } else {
                let count = document.querySelectorAll('.stop-row').length - 1;
                name = `Stop ${count} (Map)`;
                input = addStopUI();
                // We must grab the dynamically generated ID from the new input
                type = input.getAttribute('onchange').match(/'([^']+)'\)/)[1];
            }

            // Save coords and Update Input
            poiData[name] = [e.latlng.lat, e.latlng.lng];
            input.value = name;
            
            // Add to Datalist for future typing
            let opt = document.createElement('option'); opt.value = name;
            document.getElementById('locations').appendChild(opt);

            // Trigger marker update
            updateMarkerFromInput(input, type);
            setPickMode(null);
        });

        function addStopUI() {
            const container = document.getElementById('stops-container');
            const div = document.createElement('div');
            div.className = 'stop-row';
            
            // Unique ID for this specific input to track its marker
            let uniqueId = 'stop-' + new Date().getTime() + '-' + Math.floor(Math.random() * 1000);
            
            div.innerHTML = `<i class="fas fa-map-marker text-warning"></i>
                <input class="form-control form-control-sm stop-input" list="locations" placeholder="Stop" onchange="updateMarkerFromInput(this, '${uniqueId}')">
                <i class="fas fa-times text-secondary ms-2" style="cursor:pointer" onclick="this.parentElement.remove(); if(userInputMarkers['${uniqueId}']) map.removeLayer(userInputMarkers['${uniqueId}']); delete userInputMarkers['${uniqueId}'];"></i>`;
            container.insertBefore(div, container.lastElementChild);
            return div.querySelector('input');
        }

        async function calculate(algo) {
            document.querySelectorAll('.btn-algo').forEach(b => b.classList.remove('active')); event.target.classList.add('active');
            let stops = Array.from(document.querySelectorAll('.stop-input')).map(i => i.value).filter(v => v.trim() !== "");
            if(stops.length < 2) return alert("Select Start and Destination");

            let payloadStops = stops.map(s => poiData[s] ? {lat:poiData[s][0], lon:poiData[s][1], name:s} : s);
            let mode = document.querySelector('input[name="mode"]:checked').value;
            let fuel = document.getElementById('fuel-avg').value ? {avg: document.getElementById('fuel-avg').value, curr: document.getElementById('fuel-curr').value} : null;

            document.getElementById('result').style.display = 'block';
            document.getElementById('result').innerHTML = '<div class="text-white text-center"><i class="fas fa-spinner fa-spin"></i> Routing...</div>';

            let res = await fetch('/route', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({stops: payloadStops, algo: algo, fuel_params: fuel, mode: mode, time: updateTimeUI()}) });
            let data = await res.json();
            
            if(data.error) { document.getElementById('result').innerHTML = `<div class="alert alert-danger p-2 small">${data.error}</div>`; return; }

            // Clear temporary user markers (The route drawer will draw clean ones)
            Object.values(userInputMarkers).forEach(m => map.removeLayer(m));
            userInputMarkers = {};
            
            mapLayers.forEach(l => map.removeLayer(l)); mapLayers = [];
            
            if(data.mode === 'alternatives') { currentRoutes = data.routes; drawAlternatives(0, data.fuel_alert, payloadStops); }
            else drawMultiStop(data);
        }

        function drawAlternatives(idx, fuelAlert, stops) {
            mapLayers.forEach(l => map.removeLayer(l)); mapLayers = [];
            let bounds = [];
            currentRoutes.forEach((route, i) => {
                let isPri = (i === idx);
                route.segments.forEach(s => {
                    let l = L.polyline(s.coords, {color: isPri ? s.color : '#6c757d', weight: isPri ? 7 : 5, opacity: isPri ? 1 : 0.6}).addTo(map);
                    l.on('click', () => drawAlternatives(i, fuelAlert, stops));
                    if(isPri) l.bringToFront();
                    mapLayers.push(l); bounds = bounds.concat(s.coords);
                });
                if(isPri) updateResultBox(route, fuelAlert, i);
            });
            addMarkers(stops); map.fitBounds(bounds, {padding:[50,50]});
        }

        function drawMultiStop(data) {
            let bounds = [];
            data.segments.forEach(s => { let l = L.polyline(s.coords, {color: s.color, weight: 6}).addTo(map); mapLayers.push(l); bounds = bounds.concat(s.coords); });
            updateResultBox(data, data.fuel_alert, -1);
            data.ordered_stops.forEach((s, i) => {
                let c = i===0?'#198754':(i===data.ordered_stops.length-1?'#dc3545':'#fd7e14');
                let lbl = i===0?'S':(i===data.ordered_stops.length-1?'E':i);
                let m = L.marker(s.lat?[s.lat,s.lon]:poiData[s], {icon: L.divIcon({className: 'custom-div-icon', html: `<div style="background:${c};width:100%;height:100%;border-radius:50%;line-height:26px;">${lbl}</div>`, iconSize:[30,30]})}).addTo(map).bindPopup(s.name||s);
                mapLayers.push(m);
            });
            if(data.fuel_stop) mapLayers.push(L.marker(poiData[data.fuel_stop], {icon: L.divIcon({html:'<i class="fas fa-gas-pump fa-2x text-warning"></i>', className:''})}).addTo(map));
            map.fitBounds(bounds, {padding:[50,50]});
        }

        function addMarkers(stops) {
            let s = stops[0].lat ? [stops[0].lat, stops[0].lon] : poiData[stops[0]];
            let e = stops[1].lat ? [stops[1].lat, stops[1].lon] : poiData[stops[1]];
            mapLayers.push(L.marker(s, {icon: L.divIcon({className: 'custom-div-icon', html: `<div style="background:#198754;width:100%;height:100%;border-radius:50%;line-height:26px;">S</div>`, iconSize:[30,30]})}).addTo(map));
            mapLayers.push(L.marker(e, {icon: L.divIcon({className: 'custom-div-icon', html: `<div style="background:#dc3545;width:100%;height:100%;border-radius:50%;line-height:26px;">E</div>`, iconSize:[30,30]})}).addTo(map));
        }

        function updateResultBox(data, fuelAlert, idx) {
            let lbl = idx === -1 ? 'OPTIMIZED TRIP' : (idx === 0 ? 'PRIMARY ROUTE' : 'ALTERNATIVE');
            document.getElementById('result').innerHTML = `<div class="result-box"><div class="small text-info fw-bold mb-1">${lbl}</div><h2 class="fw-bold mb-0 text-white">${data.time} <small class="fs-6">min</small></h2><div class="small text-white-50">Distance: ${data.dist} km</div>${fuelAlert?`<div class="alert alert-warning py-1 small mt-2 mb-0"><i class="fas fa-exclamation-triangle"></i> Low Fuel! Station Added.</div>`:''}</div>`;
        }
    </script>
</body>
</html>
"""

if __name__ == '__main__':
    print("🚀 App Running at http://localhost:5000")
    app.run(port=5000, debug=True)