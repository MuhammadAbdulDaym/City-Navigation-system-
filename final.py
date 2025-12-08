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
# 1. CONFIGURATION & EXTENDED DATA
# ==========================================

CACHE_FILE = "islamabad_full_v9.pkl"
DB_FILE = "points.db"

# --- 1. POIs (50 Locations) ---
POIs = {
    # Landmarks & Parks
    'Faisal Mosque': (33.7299, 73.0384),
    'Pakistan Monument': (33.6934, 73.0683),
    'Daman-e-Koh': (33.7384, 73.0543),
    'Monal Pir Sohawa': (33.7439, 73.0560),
    'Rawal Lake View Park': (33.7027, 73.1261),
    'Lok Virsa Museum': (33.6946, 73.0697),
    'Shakarparian Park': (33.6917, 73.0725),
    'Fatima Jinnah Park (F-9)': (33.7073, 73.0315),
    'Rose & Jasmine Garden': (33.6985, 73.0825),
    'Islamabad Zoo': (33.7360, 73.0570),
    'Saidpur Village': (33.7445, 73.0680),
    'Trail 3 Start': (33.7342, 73.0588),
    'Trail 5 Start': (33.7410, 73.0790),
    'Shah Allah Ditta Caves': (33.7155, 72.9360),

    # Major Commercial Areas
    'The Centaurus Mall': (33.7076, 73.0501),
    'Safa Gold Mall': (33.7225, 73.0558),
    'Giga Mall (DHA)': (33.5475, 73.1560),
    'Blue Area (Saudi Pak)': (33.7133, 73.0619),
    'Zero Point': (33.6938, 73.0652),
    'F-6 Markaz (Super Market)': (33.7303, 73.0673),
    'F-7 Markaz (Jinnah Super)': (33.7208, 73.0556),
    'F-8 Markaz': (33.7135, 73.0405),
    'F-10 Markaz': (33.6946, 73.0163),
    'F-11 Markaz': (33.6825, 72.9920),
    'G-9 Markaz (Karachi Company)': (33.6934, 73.0336),
    'G-10 Markaz': (33.6790, 73.0130),
    'G-11 Markaz': (33.6655, 72.9930),
    'G-13 Markaz': (33.6450, 72.9550),
    'I-8 Markaz': (33.6677, 73.0752),
    'I-10 Markaz': (33.6420, 73.0350),

    # Universities & Govt
    'NUST H-12 (Main Gate)': (33.6456, 72.9903),
    'Bahria University E-8': (33.7145, 73.0280),
    'Air University E-9': (33.7175, 73.0240),
    'IIUI H-10': (33.6600, 73.0250),
    'COMSATS Park Road': (33.6515, 73.1565),
    'Quaid-e-Azam University': (33.7470, 73.1360),
    'Parliament House': (33.7258, 73.0965),
    'Supreme Court': (33.7275, 73.0990),
    'PIMS Hospital': (33.7040, 73.0530),
    'Shifa Int. Hospital': (33.6820, 73.0950),

    # Transport & Interchanges
    'Faizabad Interchange': (33.6615, 73.0845),
    'Golra Mor': (33.6268, 72.9708),
    'Peshawar Mor Interchange': (33.6880, 73.0450),
    'New Islamabad Airport': (33.5612, 72.8340),
    'Daewoo Terminal (H-13)': (33.6350, 72.9750),
    'Rawalpindi Railway Station': (33.5995, 73.0545),
    '26 Number Chungi': (33.6320, 72.9520),
    'Khanna Pul': (33.6285, 73.1090),
    'Tramri Chowk': (33.6550, 73.1380),
    'Rawal Chowk': (33.7070, 73.1120)
}

# --- 2. Gas Stations (15 Locations) ---
GAS_STATIONS = {
    'Shell F-6 (Super Market)': (33.7310, 73.0680),
    'PSO Blue Area': (33.7140, 73.0600),
    'Shell F-7 (Jinnah Super)': (33.7220, 73.0565),
    'Total Parco F-10': (33.6930, 73.0150),
    'Attock Petroleum F-11': (33.6835, 72.9910),
    'PSO G-9 (Kashmir Hwy)': (33.6850, 73.0350),
    'Shell G-8 Markaz': (33.7010, 73.0480),
    'Attock I-8 Markaz': (33.6660, 73.0740),
    'PSO Faizabad': (33.6620, 73.0830),
    'Total Zero Point': (33.6950, 73.0640),
    'Shell Golra Mor': (33.6280, 72.9720),
    'Hascol G-13': (33.6420, 72.9560),
    'PSO Diplomatic Enclave': (33.7260, 73.1070),
    'Total Parco Rawal Dam': (33.7040, 73.1180),
    'Shell E-11': (33.6980, 72.9850)
}

# --- 3. Restaurants (30 Locations) ---
RESTAURANTS = {
    'Savour Foods Blue Area': (33.7144, 73.0645),
    'The Monal': (33.7439, 73.0560),
    'La Montana': (33.7445, 73.0570),
    'Highland Resort': (33.7850, 73.0650),
    'Cheezious F-7': (33.7226, 73.0561),
    'KFC F-6 Super Market': (33.7297, 73.0660),
    'McDonalds F-9 Park': (33.7118, 73.0375),
    'Asian Wok G-9': (33.6925, 73.0340),
    'Habibi Restaurant I-8': (33.6685, 73.0765),
    'Tandoori F-10': (33.6933, 73.0132),
    'Street 1 Cafe F-6': (33.7275, 73.0720),
    'Tuscany Courtyard F-7': (33.7235, 73.0575),
    'Howdy F-7': (33.7215, 73.0545),
    'Ranchers I-8': (33.6670, 73.0745),
    'Kabul Restaurant F-7': (33.7218, 73.0568),
    'Tehzeeb Bakers Blue Area': (33.7095, 73.0585),
    'Burning Brownie F-6': (33.7315, 73.0665),
    'Chaaye Khana F-6': (33.7305, 73.0675),
    'Hardees F-7': (33.7220, 73.0535),
    'Subway Blue Area': (33.7130, 73.0620),
    'Dominos F-10': (33.6940, 73.0160),
    'Gloria Jeans F-11': (33.6820, 72.9915),
    '1969 Restaurant': (33.6920, 73.0850),
    'Des Pardes Saidpur': (33.7450, 73.0675),
    'Andaaz Restaurant': (33.7448, 73.0678),
    'Barki G-11': (33.6650, 72.9940),
    'New York Pizza I-8': (33.6682, 73.0758),
    'Ginyaki F-7': (33.7230, 73.0550),
    'Tayto Centaurus': (33.7076, 73.0501),
    'Burger Fest F-7': (33.7210, 73.0580)
}

# --- 4. Hotels (40 Locations) ---
HOTELS = {
    'Islamabad Serena Hotel': (33.7236, 73.0970),
    'Islamabad Marriott Hotel': (33.7335, 73.0863),
    'The Centaurus Hotel': (33.7076, 73.0501),
    'Ramada by Wyndham': (33.6923, 73.1165),
    'Islamabad Hotel': (33.7042, 73.0805),
    'Best Western Premier': (33.6980, 73.1100),
    'Envoy Continental': (33.7115, 73.0565),
    'Crown Plaza': (33.7090, 73.0575),
    'Hotel One Super Market': (33.7300, 73.0655),
    'Shelton s Rezidor': (33.6935, 73.0345),
    'Grace Guest House I-8': (33.6665, 73.0735),
    'Reina Boutique Hotel G-6': (33.7180, 73.0750),
    'Grand Islamabad Hotel': (33.7150, 73.0550),
    'Hotel Hillview F-7': (33.7212, 73.0560),
    'Roomy Signature F-6': (33.7320, 73.0640),
    'Hotel Al-Markaz G-9': (33.6930, 73.0330),
    'Nexus Grace F-10': (33.6950, 73.0150),
    'Prestige Residence F-8': (33.7120, 73.0390),
    'Viridi Hotel Blue Area': (33.7130, 73.0610),
    'Chalet Islamabad F-6': (33.7280, 73.0700),
    'Magnolia Guest House': (33.7250, 73.0600),
    'Capetown Guest House': (33.7290, 73.0630),
    'Savoy Inn G-7': (33.7020, 73.0650),
    'Harvey s Guest House': (33.6640, 73.0760),
    'Millennium Hotel': (33.6960, 73.0180),
    'Royal Manor F-10': (33.6930, 73.0140),
    'Dreamland Hotel G-8': (33.7000, 73.0470),
    'River View Hotel': (33.6900, 73.1150),
    'Sina Hotel G-9': (33.6920, 73.0320),
    'Paramount Hotel': (33.7100, 73.0580),
    'Regency Hotel': (33.7125, 73.0595),
    'New Cape Grace': (33.6850, 72.9900),
    'Liviara Guest House': (33.6800, 72.9950),
    'Bella Hotel F-10': (33.6955, 73.0170),
    'Signature Hotel E-11': (33.7010, 72.9800),
    'Sunset Motel': (33.6300, 72.9700),
    'Tulip Guest House': (33.7200, 73.0520),
    'Faran Hotel G-9': (33.6940, 73.0350),
    'Pak Palace Hotel': (33.7050, 73.0800),
    'Jasmine Inn': (33.6910, 73.0360)
}

# --- 5. ATMs (10 Locations) ---
ATMS = {
    'HBL F-7 Markaz': (33.7215, 73.0543),
    'MCB I-8 Markaz': (33.6680, 73.0760),
    'Meezan Bank F-10': (33.6942, 73.0155),
    'Allied Bank Blue Area': (33.7088, 73.0592),
    'Bank Alfalah G-9': (33.6930, 73.0330),
    'Standard Chartered F-6': (33.7312, 73.0665),
    'Askari Bank F-11': (33.6822, 72.9918),
    'UBL G-11 Markaz': (33.6658, 72.9935),
    'Soneri Bank I-10': (33.6425, 73.0355),
    'Faysal Bank F-8': (33.7138, 73.0408)
}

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

    # 2) Sync Logic: If count < 100, we probably have old data, wipe and re-seed
    cur.execute("SELECT COUNT(*) AS c FROM locations")
    count = cur.fetchone()["c"]

    total_new_points = len(POIs) + len(GAS_STATIONS) + len(RESTAURANTS) + len(ATMS) + len(HOTELS)

    if count < total_new_points:
        print(f"♻️ Detected old or empty DB (Count: {count}). Reseeding {total_new_points} points...")
        cur.execute("DELETE FROM locations")  # Wipe old data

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
        print("✅ Database refreshed with new coordinates.")
    else:
        print(f"✅ Database already contains {count} points.")

    conn.close()

def get_point_by_name(name):
    # Try local dicts first for speed (and to fix the fuel logic issue)
    if name in POIs: return POIs[name]
    if name in GAS_STATIONS: return GAS_STATIONS[name]
    if name in RESTAURANTS: return RESTAURANTS[name]
    if name in HOTELS: return HOTELS[name]
    if name in ATMS: return ATMS[name]

    # Fallback to DB
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT lat, lon FROM locations WHERE name = ?", (name,))
    row = cur.fetchone()
    conn.close()
    if row:
        return (row["lat"], row["lon"])
    return None

def get_points_by_category(category):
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
    # Expanded bounding box to cover Airport and Highland Resort
    G = ox.graph_from_point((33.6938, 73.0652), dist=18000, network_type='drive')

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
    if isinstance(stop, dict): return stop['lat'], stop['lon']
    return get_point_by_name(stop)

def find_nearest_node(lat, lon):
    if not lat or not lon: return None
    return ox.distance.nearest_nodes(G, lon, lat)

def calculate_route_manager(stops, algo, fuel_params, mode, start_time_str):
    h, m = map(int, start_time_str.split(':'))
    current_time_min = h * 60 + m
    metric = 'dist' if algo == 'dijkstra' else 'time'

    fuel_alert = False
    stop_added = None

    # --- FUEL LOGIC FIXED ---
    if fuel_params is not None:
        try:
            avg_raw = str(fuel_params.get('avg', '')).strip()
            curr_raw = str(fuel_params.get('curr', '')).strip()

            # only run logic if BOTH fields have something
            if avg_raw != '' and curr_raw != '':
                avg_kpl = float(avg_raw)
                curr_liters = float(curr_raw)

                if avg_kpl > 0 and curr_liters >= 0:
                    max_range_km = avg_kpl * curr_liters

                    # estimate route distance quickly
                    total_est_dist = 0.0
                    for i in range(len(stops) - 1):
                        p1 = get_lat_lon(stops[i])
                        p2 = get_lat_lon(stops[i+1])
                        if p1 is None or p2 is None:
                            continue
                        dist_km = math.dist(p1, p2) * 111 * 1.3
                        total_est_dist += dist_km

                    if total_est_dist > max_range_km:
                        fuel_alert = True
                        s_lat, s_lon = get_lat_lon(stops[0])

                        if GAS_STATIONS:
                            best_st_name = min(
                                GAS_STATIONS.keys(),
                                key=lambda k: math.dist((s_lat, s_lon), GAS_STATIONS[k])
                            )
                            stops.insert(1, best_st_name)
                            stop_added = best_st_name
                            print(f"⛽ Low Fuel! Rerouting via {best_st_name}")
                        else:
                            print("⚠️ Gas stations dict is empty.")
        except Exception as e:
            print(f"Fuel Logic Error: {e}")

    # --- ROUTING LOGIC ---

    # Case 1: Standard Start -> End (No fuel stop added)
    if len(stops) == 2:
        s_n = find_nearest_node(*get_lat_lon(stops[0]))
        e_n = find_nearest_node(*get_lat_lon(stops[1]))

        res1 = run_search(s_n, e_n, mode, algo, current_time_min, metric=metric)
        if not res1: return {'error': 'No path found'}

        # Calculate Alternative
        path_edges = [(res1['simple_path'][i], res1['simple_path'][i+1]) for i in range(len(res1['simple_path'])-1)]
        res2 = run_search(s_n, e_n, mode, algo, current_time_min, penalty_edges=path_edges, metric=metric)

        routes = [{**res1, 'type': 'Primary'}]
        if res2 and res2['simple_path'] != res1['simple_path']: routes.append({**res2, 'type': 'Alternative'})

        return {
            'mode': 'alternatives',
            'routes': routes,
            'fuel_alert': fuel_alert,
            'fuel_stop': stop_added
        }

    # Case 2: Multi-stop (User added stops OR Fuel stop was inserted)
    else:
        all_segs = []
        tt, td = 0, 0

        final_stops_list = []
        for s in stops:
            if isinstance(s, str):
                lat, lon = get_lat_lon(s)
                final_stops_list.append({'name': s, 'lat': lat, 'lon': lon})
            else:
                final_stops_list.append(s)

        for i in range(len(stops) - 1):
            coords1 = get_lat_lon(stops[i])
            coords2 = get_lat_lon(stops[i+1])

            s_n = find_nearest_node(*coords1)
            e_n = find_nearest_node(*coords2)

            res = run_search(s_n, e_n, mode, algo, current_time_min, metric=metric)
            if res:
                all_segs.extend(res['segments'])
                tt += res['time']
                td += res['dist']
                current_time_min = res['arrival_clock'] + 5  # 5 min stopover

        return {
            'mode': 'multistop',
            'segments': all_segs,
            'ordered_stops': final_stops_list,
            'time': tt,
            'dist': round(td, 1),
            'fuel_alert': fuel_alert,
            'fuel_stop': stop_added
        }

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
    category = data['category']

    rows = get_points_by_category(category)

    results = []
    for row in rows:
        name = row["name"]
        plat = row["lat"]
        plon = row["lon"]
        dist = math.sqrt((lat - plat) ** 2 + (lon - plon) ** 2)
        results.append({
            'name': name,
            'lat': plat,
            'lon': plon,
            'dist': dist
        })

    results.sort(key=lambda x: x['dist'])
    return jsonify(results[:5])  # Return top 5

@app.route('/')
def home():
    if not adj_list:
        return "<h3>⏳ Downloading Map... Refresh in 30s.</h3>"

    # Get POIs and gas stations from DB to populate Datalist
    poi_rows = get_points_by_category("poi")
    gas_rows = get_points_by_category("gas")
    hotel_rows = get_points_by_category("hotel")
    rest_rows = get_points_by_category("restaurant")

    # Combine all for search bar
    combined_dict = {}
    for r in poi_rows + gas_rows + hotel_rows + rest_rows:
        combined_dict[r["name"]] = (r["lat"], r["lon"])

    return render_template_string(HTML_UI, pois=combined_dict)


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
        <button class="nearest-btn" id="btn-gas" onclick="toggleNearest('gas')"><i class="fas fa-gas-pump"></i> Gas</button>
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
                    <div class="input-group input-group-sm mb-2"><span class="input-group-text">Avg (km/l)</span><input type="number" id="fuel-avg" class="form-control" placeholder="12"></div>
                    <div class="input-group input-group-sm"><span class="input-group-text">Vol (L)</span><input type="number" id="fuel-curr" class="form-control" placeholder="5"></div>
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

            if (userInputMarkers[type]) map.removeLayer(userInputMarkers[type]);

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
                
                let iconClass = category === 'restaurant' ? 'fa-utensils' : (category === 'atm' ? 'fa-money-bill-wave' : (category === 'hotel' ? 'fa-bed' : 'fa-gas-pump'));
                let color = category === 'restaurant' ? '#fd7e14' : (category === 'atm' ? '#198754' : (category === 'hotel' ? '#6610f2' : '#ffc107'));
                
                items.forEach(item => {
                    let html = `<div style="background:${color};width:36px;height:36px;border-radius:50%;border:2px solid white;display:flex;justify-content:center;align-items:center;box-shadow:0 5px 15px rgba(0,0,0,0.3)">
                                    <i class="fas ${iconClass} ${category=='gas'?'text-dark':'text-white'}"></i>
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
                type = input.getAttribute('onchange').match(/'([^']+)'\)/)[1];
            }

            poiData[name] = [e.latlng.lat, e.latlng.lng];
            input.value = name;
            let opt = document.createElement('option'); opt.value = name;
            document.getElementById('locations').appendChild(opt);

            updateMarkerFromInput(input, type);
            setPickMode(null);
        });

        function addStopUI() {
            const container = document.getElementById('stops-container');
            const div = document.createElement('div');
            div.className = 'stop-row';
            let uniqueId = 'stop-' + new Date().getTime() + '-' + Math.floor(Math.random() * 1000);
            
            div.innerHTML = `<i class="fas fa-map-marker text-warning"></i>
                <input class="form-control form-control-sm stop-input" list="locations" placeholder="Stop" onchange="updateMarkerFromInput(this, '${uniqueId}')">
                <i class="fas fa-times text-secondary ms-2" style="cursor:pointer" onclick="this.parentElement.remove(); if(userInputMarkers['${uniqueId}']) map.removeLayer(userInputMarkers['${uniqueId}']); delete userInputMarkers['${uniqueId}'];"></i>`;
            container.insertBefore(div, container.lastElementChild);
            return div.querySelector('input');
        }

        async function calculate(algo) {
            document.querySelectorAll('.btn-algo').forEach(b => b.classList.remove('active'));
            event.target.classList.add('active');

            let stops = Array.from(document.querySelectorAll('.stop-input')).map(i => i.value).filter(v => v.trim() !== "");
            if(stops.length < 2) return alert("Select Start and Destination");

            let payloadStops = stops.map(s => poiData[s] ? {lat:poiData[s][0], lon:poiData[s][1], name:s} : s);
            let mode = document.querySelector('input[name="mode"]:checked').value;

            // FUEL: send if either field is filled; backend will validate
            let avgVal  = document.getElementById('fuel-avg').value;
            let currVal = document.getElementById('fuel-curr').value;
            let fuel = (avgVal !== '' || currVal !== '') ? { avg: avgVal, curr: currVal } : null;

            document.getElementById('result').style.display = 'block';
            document.getElementById('result').innerHTML = '<div class="text-white text-center"><i class="fas fa-spinner fa-spin"></i> Routing...</div>';

            let res = await fetch('/route', { 
                method: 'POST', 
                headers: {'Content-Type': 'application/json'}, 
                body: JSON.stringify({stops: payloadStops, algo: algo, fuel_params: fuel, mode: mode, time: updateTimeUI()}) 
            });
            let data = await res.json();
            
            if(data.error) { 
                document.getElementById('result').innerHTML = `<div class="alert alert-danger p-2 small">${data.error}</div>`; 
                return; 
            }

            Object.values(userInputMarkers).forEach(m => map.removeLayer(m));
            userInputMarkers = {};
            
            mapLayers.forEach(l => map.removeLayer(l)); 
            mapLayers = [];
            
            if(data.mode === 'alternatives') { 
                currentRoutes = data.routes; 
                drawAlternatives(0, data.fuel_alert, payloadStops); 
            }
            else drawMultiStop(data);
        }

        function drawAlternatives(idx, fuelAlert, stops) {
            mapLayers.forEach(l => map.removeLayer(l)); 
            mapLayers = [];
            let bounds = [];
            currentRoutes.forEach((route, i) => {
                let isPri = (i === idx);
                route.segments.forEach(s => {
                    let l = L.polyline(s.coords, {color: isPri ? s.color : '#6c757d', weight: isPri ? 7 : 5, opacity: isPri ? 1 : 0.6}).addTo(map);
                    l.on('click', () => drawAlternatives(i, fuelAlert, stops));
                    if(isPri) l.bringToFront();
                    mapLayers.push(l); 
                    bounds = bounds.concat(s.coords);
                });
                if(isPri) updateResultBox(route, fuelAlert, i);
            });
            addMarkers(stops); 
            map.fitBounds(bounds, {padding:[50,50]});
        }

  function drawMultiStop(data) {
    let bounds = [];
    data.segments.forEach(s => { 
        let l = L.polyline(s.coords, {color: s.color, weight: 6}).addTo(map); 
        mapLayers.push(l); 
        bounds = bounds.concat(s.coords); 
    });
    updateResultBox(data, data.fuel_alert, -1);
    
    const fuelName = data.fuel_stop || null;

    data.ordered_stops.forEach((s, i) => {
        let name = s.name || s;
        let latlng = s.lat ? [s.lat, s.lon] : poiData[s];

        let isStart = (i === 0);
        let isEnd   = (i === data.ordered_stops.length - 1);
        let isFuel  = fuelName && name === fuelName;

        let iconOptions;

        if (isFuel) {
            // GAS STATION ICON
            let html = `
                <div style="background:#ffc107;width:36px;height:36px;border-radius:50%;
                            border:2px solid white;display:flex;justify-content:center;
                            align-items:center;box-shadow:0 5px 15px rgba(0,0,0,0.3)">
                    <i class="fas fa-gas-pump text-dark"></i>
                </div>`;
            iconOptions = { className: '', html: html, iconSize: [36, 36] };
        } else {
            // normal S / E / numbered stop
            let c   = isStart ? '#198754' : (isEnd ? '#dc3545' : '#fd7e14');
            let lbl = isStart ? 'S' : (isEnd ? 'E' : i);
            let html = `<div style="background:${c};width:100%;height:100%;border-radius:50%;line-height:26px;">${lbl}</div>`;
            iconOptions = { className: 'custom-div-icon', html: html, iconSize: [30, 30] };
        }

        let m = L.marker(latlng, { 
            icon: L.divIcon(iconOptions) 
        }).addTo(map).bindPopup(name);

        mapLayers.push(m);
    });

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
