import http.server
import socketserver
import json
import sqlite3
import re
import math
from datetime import datetime, timedelta
import urllib.parse
import random
import os
import urllib.request

PORT = 8000
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "complaints.db")

# NLP Configuration
DEPARTMENTS = ["Banking", "Telecom", "E-commerce", "Insurance", "Utilities"]
CATEGORIES = ["Billing", "Fraud/Security", "Service Quality", "Delivery", "Privacy"]

DEPT_KEYWORDS = {
    "Banking": ["bank", "credit", "card", "transaction", "account", "loan", "mortgage", "deposit", "payment", "transfer", "atm", "checking", "savings", "interest", "fee", "wire", "checking", "routing"],
    "Telecom": ["phone", "mobile", "internet", "fiber", "wifi", "network", "signal", "coverage", "broadband", "carrier", "cellular", "data", "call", "sms", "roaming", "recharge", "modem", "router"],
    "E-commerce": ["order", "delivery", "item", "shipping", "package", "refund", "product", "seller", "shop", "purchase", "cart", "checkout", "delivery", "merchant", "delay", "receipt"],
    "Insurance": ["claim", "policy", "premium", "insurance", "payout", "deductible", "coverage", "insurer", "accident", "co-pay", "benefit", "liability"],
    "Utilities": ["electricity", "water", "gas", "power", "outage", "blackout", "meter", "grid", "heating", "utility", "sewer", "pipeline", "generator"]
}

CAT_KEYWORDS = {
    "Billing": ["bill", "charge", "fee", "invoice", "overcharge", "price", "rate", "tariff", "payment", "costly", "expensive", "refund", "double", "autopay", "statement"],
    "Fraud/Security": ["fraud", "scam", "hack", "phishing", "stolen", "unauthorized", "compromised", "alert", "theft", "security", "breach", "scammed", "malware", "leak"],
    "Service Quality": ["slow", "bad", "poor", "support", "customer service", "delay", "network", "signal", "error", "failure", "rude", "help", "wait", "unresponsive", "disconnected"],
    "Delivery": ["delivery", "shipping", "package", "carrier", "lost", "transit", "delay", "tracking", "order", "arrived", "address", "undelivered", "box"],
    "Privacy": ["data", "privacy", "tracking", "leak", "share", "permission", "consent", "hack", "terms", "access", "personal", "gdpr", "spy", "cookies"]
}

CRITICAL_KEYWORDS = ["hack", "breach", "stolen", "fraud", "identity", "theft", "lawsuit", "legal", "scam", "scammed", "unauthorized", "blackout", "outage", "gas leak"]
HIGH_KEYWORDS = ["double charge", "non-delivery", "no signal", "locked account", "blocked", "billing dispute", "overcharge", "delayed refund"]
MEDIUM_KEYWORDS = ["slow support", "high bill", "poor coverage", "rude agent", "wait time"]

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            department TEXT NOT NULL,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            status TEXT DEFAULT 'Pending'
        )
    """)
    conn.commit()
    conn.close()

def classify_text_gemini(text, api_key):
    # ponytail: call external API via pure standard library urllib to avoid packages
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
    prompt = (
        "You are an NLP complaint classifier. Analyze this complaint and return a JSON object with "
        "exactly these keys: 'department' (must be one of: Banking, Telecom, E-commerce, Insurance, Utilities), "
        "'category' (must be one of: Billing, Fraud/Security, Service Quality, Delivery, Privacy), "
        "and 'severity' (must be one of: Low, Medium, High, Critical).\n\n"
        f"Complaint: \"{text}\"\n\n"
        "Return ONLY the raw JSON object, no markdown, no explanation."
    )
    payload = {
        "contents": [{
            "parts": [{"text": prompt}]
        }],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }
    
    headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    
    with urllib.request.urlopen(req, timeout=5) as response:
        res_data = json.loads(response.read().decode("utf-8"))
        content_text = res_data["candidates"][0]["content"]["parts"][0]["text"].strip()
        parsed = json.loads(content_text)
        
        dept = parsed.get("department", "Banking")
        cat = parsed.get("category", "Service Quality")
        sev = parsed.get("severity", "Low")
        
        if dept not in DEPARTMENTS: dept = "Banking"
        if cat not in CATEGORIES: cat = "Service Quality"
        if sev not in ["Low", "Medium", "High", "Critical"]: sev = "Low"
        
        return dept, cat, sev

def log_anomalies_to_file(anomalies):
    log_file = os.path.join(BASE_DIR, "anomalies.log")
    existing = set()
    if os.path.exists(log_file):
        with open(log_file, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^\[(.*?)\] (.*?) - (.*?):", line)
                if m:
                    existing.add((m.group(1), m.group(2), m.group(3)))
                    
    with open(log_file, "a", encoding="utf-8") as f:
        for a in anomalies:
            key = (a["date"], a["department"], a["category"])
            if key not in existing:
                timestamp_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                f.write(f"[{a['date']}] {a['department']} - {a['category']}: Spike detected (Vol: {a['volume']} vs Avg: {a['baseline']}) | Logged at {timestamp_now}\n")

def classify_text(text):
    # Try Gemini API if key is present
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        try:
            return classify_text_gemini(text, api_key)
        except Exception:
            # ponytail: silent fallback to keyword classifier if API rate limits or offline
            pass

    tokens = set(re.findall(r"\b\w+\b", text.lower()))
    
    # Department Match
    dept_scores = {d: 0 for d in DEPARTMENTS}
    for d, keywords in DEPT_KEYWORDS.items():
        for kw in keywords:
            if kw in text.lower():  # substring match for phrase keywords
                dept_scores[d] += 2
            # word match
            for t in tokens:
                if t == kw:
                    dept_scores[d] += 1
    
    dept = max(dept_scores, key=dept_scores.get)
    if dept_scores[dept] == 0:
        dept = "E-commerce"  # Default fallback
        
    # Category Match
    cat_scores = {c: 0 for c in CATEGORIES}
    for c, keywords in CAT_KEYWORDS.items():
        for kw in keywords:
            if kw in text.lower():
                cat_scores[c] += 2
            for t in tokens:
                if t == kw:
                    cat_scores[c] += 1
                    
    cat = max(cat_scores, key=cat_scores.get)
    if cat_scores[cat] == 0:
        # Contextual default
        if dept == "Telecom":
            cat = "Service Quality"
        elif dept == "E-commerce":
            cat = "Delivery"
        else:
            cat = "Billing"

    # Severity Match
    severity_score = 0
    text_lower = text.lower()
    for kw in CRITICAL_KEYWORDS:
        if kw in text_lower:
            severity_score += 4
    for kw in HIGH_KEYWORDS:
        if kw in text_lower:
            severity_score += 2
    for kw in MEDIUM_KEYWORDS:
        if kw in text_lower:
            severity_score += 1
            
    if severity_score >= 4:
        severity = "Critical"
    elif severity_score >= 2:
        severity = "High"
    elif severity_score >= 1:
        severity = "Medium"
    else:
        severity = "Low"
        
    return dept, cat, severity

def run_anomaly_detection(z_threshold=2.0, min_volume=3):
    # ponytail: O(N) memory scan, standard SQLite queries. Correct for standard sample.
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Get total count per day per department + category
    cursor.execute("""
        SELECT substr(timestamp, 1, 10) as date, department, category, COUNT(*) as count 
        FROM complaints 
        GROUP BY date, department, category
        ORDER BY date ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    
    # Pivot rows into a lookup: {(department, category): {date: count}}
    data = {}
    for date, dept, cat, count in rows:
        key = (dept, cat)
        if key not in data:
            data[key] = {}
        data[key][date] = count
        
    anomalies = []
    
    # Run Z-score check on each slice
    for (dept, cat), dates in data.items():
        counts = list(dates.values())
        if len(counts) < 5:
            continue  # Need at least 5 data points to form a baseline
            
        mean = sum(counts) / len(counts)
        variance = sum((x - mean) ** 2 for x in counts) / len(counts)
        std_dev = math.sqrt(variance)
        
        # If std_dev is very low, mock a nominal std dev to avoid division by zero or hypersensitivity
        if std_dev < 0.5:
            std_dev = 0.5
            
        for date, count in dates.items():
            z_score = (count - mean) / std_dev
            # Threshold: Count must be >= min_volume
            # and z_score > z_threshold (surges)
            if z_score > z_threshold and count >= min_volume:
                anomalies.append({
                    "date": date,
                    "department": dept,
                    "category": cat,
                    "volume": count,
                    "baseline": round(mean, 2),
                    "z_score": round(z_score, 2),
                    "message": f"Critical spike in {dept} ({cat}): {count} complaints vs baseline avg {round(mean, 1)}"
                })
                
    # Log anomalies to anomalies.log
    log_anomalies_to_file(anomalies)
    return sorted(anomalies, key=lambda x: x["date"], reverse=True)

def generate_mock_data():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM complaints")
    
    # Complaint text templates for high-fidelity mocks
    templates = {
        "Banking": {
            "Billing": [
                "Charged a monthly fee on my checking account despite meeting the minimum balance.",
                "Disputed an annual fee on my credit card that was promised to be waived.",
                "Double charge on my visa debit card during online payment at merchant."
            ],
            "Fraud/Security": [
                "Unauthorized transfer of $500 from my savings account to a strange external routing number.",
                "Received a phishing link claiming to be my bank and my card is now compromised.",
                "Fell victim to a spoofed phone call scam posing as the bank's fraud prevention team."
            ],
            "Service Quality": [
                "Waited on hold for over an hour for the mortgage service hotline.",
                "The mobile banking application keeps crashing on my device whenever I check my account balance."
            ]
        },
        "Telecom": {
            "Billing": [
                "Charged for data roaming on my bill even though I kept mobile data turned off while overseas.",
                "My internet broadband package price hiked by 30% without notice."
            ],
            "Service Quality": [
                "Fiber broadband internet drops connection every few hours, making work impossible.",
                "No mobile network signal in my residential area. Constantly dropped calls.",
                "Extremely slow LTE download speeds, barely reaching 1 Mbps."
            ]
        },
        "E-commerce": {
            "Delivery": [
                "Order still shows in transit after two weeks. Tracking has not updated.",
                "Package was marked as delivered but nothing is at my door or mailbox.",
                "Received a completely broken item and the shipping box was heavily damaged."
            ],
            "Billing": [
                "Charged twice at checkout page for my order. Still waiting for refund.",
                "Seller refused to honor a coupon discount code that was applied to my basket."
            ]
        },
        "Insurance": {
            "Service Quality": [
                "The agent was highly unresponsive and did not follow up on my auto insurance query.",
                "My health claim is taking over 60 days to process with no updates."
            ],
            "Billing": [
                "Premium price increased significantly despite no accident history or claims filed."
            ]
        },
        "Utilities": {
            "Billing": [
                "Electric bill is three times higher than normal, water meter reading must be incorrect.",
                "Double payment billed on my gas utility autopay system."
            ],
            "Service Quality": [
                "Power blackout in our grid area has left us without electricity for 12 hours.",
                "No running water since yesterday. Water utility service line has been broken."
            ]
        }
    }
    
    today = datetime.now()
    records = []
    
    # Loop back 30 days
    for i in range(30):
        current_date = today - timedelta(days=30 - i)
        date_str = current_date.strftime("%Y-%m-%d")
        
        # Baselines: 2-4 random complaints daily
        daily_count = random.randint(2, 4)
        for _ in range(daily_count):
            dept = random.choice(list(templates.keys()))
            cat = random.choice(list(templates[dept].keys()))
            txt = random.choice(templates[dept][cat])
            
            # Add randomized words to ensure uniqueness
            txt = f"{txt} [Ref: {random.randint(1000, 9999)}]"
            
            _, _, sev = classify_text(txt)
            status = random.choice(["Pending", "In Progress", "Resolved"])
            # Format timestamp with random hour
            timestamp = f"{date_str} {random.randint(9, 17):02d}:{random.randint(0, 59):02d}:00"
            records.append((txt, dept, cat, sev, timestamp, status))
            
        # Inject Spikes:
        # Day 10 spike: Telecom Service Quality Outage
        if i == 10:
            telecom_outages = [
                "Complete network blackout, no cellular service at all.",
                "No mobile signal since this morning. SOS emergency calls only.",
                "My data service is completely dead. Carrier has dropped network.",
                "Dropped calls and failure to send SMS in entire postcode.",
                "Cell tower is down in my neighborhood, cannot connect to LTE.",
                "Broadband internet connection lost completely. Red light on router.",
                "Fiber cut outage has disrupted all services in the town.",
                "Home wifi drops every 2 minutes. Fiber line outage reported."
            ]
            for txt in telecom_outages:
                timestamp = f"{date_str} {random.randint(8, 14):02d}:{random.randint(0, 59):02d}:00"
                records.append((txt, "Telecom", "Service Quality", "High", timestamp, "Pending"))
                
        # Day 20 spike: Banking Fraud wave
        if i == 20:
            banking_frauds = [
                "Stolen debit card details used to make 5 online merchant purchases.",
                "Unauthorized visa transaction alert of $2000 from luxury brand shop.",
                "Phishing scam compromised my password, someone drained my savings account.",
                "Identity theft suspect opened a credit card line in my name.",
                "Compromised credit card details used to withdraw ATM cash abroad.",
                "Scammed by automated voice call claiming my bank routing was compromised.",
                "Fraud alert on my credit account. Someone tried to wire money out."
            ]
            for txt in banking_frauds:
                timestamp = f"{date_str} {random.randint(10, 16):02d}:{random.randint(0, 59):02d}:00"
                records.append((txt, "Banking", "Fraud/Security", "Critical", timestamp, "Pending"))
                
        # Day 25 spike: Utilities Power Outage
        if i == 25:
            utility_outages = [
                "Electricity outage. The whole neighborhood has gone completely dark.",
                "Power blackout grid failure has stopped all electrical heating systems.",
                "No electricity since midnight. Utility transformer exploded.",
                "Blackout in utility zone. Substation failure reported.",
                "Power grid failure has left us in the freezing cold.",
                "Electric outage reports across the state. Grid down."
            ]
            for txt in utility_outages:
                timestamp = f"{date_str} {random.randint(18, 22):02d}:{random.randint(0, 59):02d}:00"
                records.append((txt, "Utilities", "Service Quality", "High", timestamp, "Pending"))
                
    cursor.executemany("""
        INSERT INTO complaints (text, department, category, severity, timestamp, status)
        VALUES (?, ?, ?, ?, ?, ?)
    """, records)
    conn.commit()
    conn.close()

class ComplaintHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # ponytail: quiet logging to keep console clean
        pass
        
    def do_GET(self):
        url_parsed = urllib.parse.urlparse(self.path)
        path = url_parsed.path
        
        # Route API Endpoints
        if path == "/api/complaints":
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM complaints ORDER BY timestamp DESC LIMIT 100")
            rows = cursor.fetchall()
            conn.close()
            
            data = []
            for row in rows:
                data.append({
                    "id": row[0],
                    "text": row[1],
                    "department": row[2],
                    "category": row[3],
                    "severity": row[4],
                    "timestamp": row[5],
                    "status": row[6]
                })
            
            self.send_json_response(data)
            
        elif path == "/api/trends":
            # Return aggregated trend data
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            
            # Fetch daily count per department over last 30 days
            cursor.execute("""
                SELECT substr(timestamp, 1, 10) as date, department, COUNT(*) as count
                FROM complaints
                GROUP BY date, department
                ORDER BY date ASC
            """)
            rows = cursor.fetchall()
            conn.close()
            
            # Pivot by date
            trend_data = {}
            for date, dept, count in rows:
                if date not in trend_data:
                    trend_data[date] = {d: 0 for d in DEPARTMENTS}
                trend_data[date][dept] = count
                
            z_threshold = 2.0
            min_volume = 3
            if url_parsed.query:
                params = urllib.parse.parse_qs(url_parsed.query)
                if "z_threshold" in params:
                    try: z_threshold = float(params["z_threshold"][0])
                    except ValueError: pass
                if "min_volume" in params:
                    try: min_volume = int(params["min_volume"][0])
                    except ValueError: pass
                    
            anomalies = run_anomaly_detection(z_threshold, min_volume)
            
            self.send_json_response({
                "trends": trend_data,
                "anomalies": anomalies
            })
            
        elif path == "/api/export-csv":
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("SELECT id, timestamp, department, category, severity, status, text FROM complaints ORDER BY timestamp DESC")
            rows = cursor.fetchall()
            conn.close()
            
            # Build CSV
            csv_lines = ["ID,Timestamp,Department,Category,Severity,Status,Complaint Text"]
            for row in rows:
                escaped_row = []
                for val in row:
                    val_str = str(val)
                    if "," in val_str or '"' in val_str or "\n" in val_str:
                        val_str = '"' + val_str.replace('"', '""') + '"'
                    escaped_row.append(val_str)
                csv_lines.append(",".join(escaped_row))
                
            csv_data = "\n".join(csv_lines)
            
            self.send_response(200)
            self.send_header("Content-type", "text/csv")
            self.send_header("Content-Disposition", "attachment; filename=complaints_export.csv")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(csv_data.encode("utf-8"))
            
        elif path == "/api/dashboard-stats":
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            
            # Total counts & statuses
            cursor.execute("SELECT COUNT(*), SUM(case when status='Pending' then 1 else 0 end), SUM(case when status='Resolved' then 1 else 0 end) FROM complaints")
            total, pending, resolved = cursor.fetchone()
            
            # Severity counts
            cursor.execute("SELECT severity, COUNT(*) FROM complaints GROUP BY severity")
            severity_counts = {row[0]: row[1] for row in cursor.fetchall()}
            
            # Heatmap data (Dept x Cat) -> count and severity weight
            cursor.execute("""
                SELECT department, category, COUNT(*),
                SUM(case when severity='Critical' then 4 when severity='High' then 3 when severity='Medium' then 2 else 1 end)
                FROM complaints
                GROUP BY department, category
            """)
            heatmap_rows = cursor.fetchall()
            conn.close()
            
            heatmap = []
            for dept, cat, count, sev_sum in heatmap_rows:
                avg_sev = round(sev_sum / count, 1) if count > 0 else 0
                heatmap.append({
                    "department": dept,
                    "category": cat,
                    "count": count,
                    "risk_index": avg_sev  # 1 to 4 scale
                })
                
            self.send_json_response({
                "total": total or 0,
                "pending": pending or 0,
                "resolved": resolved or 0,
                "severities": {
                    "Critical": severity_counts.get("Critical", 0),
                    "High": severity_counts.get("High", 0),
                    "Medium": severity_counts.get("Medium", 0),
                    "Low": severity_counts.get("Low", 0)
                },
                "heatmap": heatmap
            })
            
        else:
            # Serve Static Files
            if path == "/":
                path = "/index.html"
                
            base_dir = os.path.dirname(os.path.abspath(__file__))
            local_path = os.path.join(base_dir, path.lstrip("/"))
            if os.path.exists(local_path) and os.path.isfile(local_path):
                # Determine Content-Type
                if path.endswith(".html"):
                    ctype = "text/html"
                elif path.endswith(".css"):
                    ctype = "text/css"
                elif path.endswith(".js"):
                    ctype = "application/javascript"
                else:
                    ctype = "application/octet-stream"
                    
                self.send_response(200)
                self.send_header("Content-type", ctype)
                self.end_headers()
                
                with open(local_path, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_error(404, "File Not Found")
                
    def do_POST(self):
        url_parsed = urllib.parse.urlparse(self.path)
        path = url_parsed.path
        
        if path == "/api/complaints":
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            payload = json.loads(post_data.decode("utf-8"))
            
            text = payload.get("text", "").strip()
            if not text:
                self.send_error(400, "Missing Text")
                return
                
            dept, cat, sev = classify_text(text)
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO complaints (text, department, category, severity, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (text, dept, cat, sev, timestamp))
            inserted_id = cursor.lastrowid
            conn.commit()
            conn.close()
            
            self.send_json_response({
                "id": inserted_id,
                "text": text,
                "department": dept,
                "category": cat,
                "severity": sev,
                "timestamp": timestamp,
                "status": "Pending"
            })
            
        elif path == "/api/generate-mock":
            generate_mock_data()
            self.send_json_response({"status": "success", "message": "30-day baseline complaints and spikes seeded."})
            
        elif path == "/api/complaints/resolve":
            content_length = int(self.headers["Content-Length"])
            post_data = self.rfile.read(content_length)
            payload = json.loads(post_data.decode("utf-8"))
            complaint_id = payload.get("id")
            
            if not complaint_id:
                self.send_error(400, "Missing Complaint ID")
                return
                
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("UPDATE complaints SET status = 'Resolved' WHERE id = ?", (complaint_id,))
            conn.commit()
            conn.close()
            
            self.send_json_response({"status": "success", "message": f"Complaint {complaint_id} marked as resolved."})
            
        else:
            self.send_error(404, "Endpoint Not Found")
            
    def send_json_response(self, data):
        self.send_response(200)
        self.send_header("Content-type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

def main():
    init_db()
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM complaints")
    count = c.fetchone()[0]
    conn.close()
    if count == 0:
        print("Empty database. Seeding mock complaints with anomalies...")
        generate_mock_data()
        
    handler = ComplaintHandler
    with socketserver.TCPServer(("", PORT), handler) as httpd:
        print(f"Dynamic Policy Input Server running at: http://localhost:{PORT}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server...")

if __name__ == "__main__":
    main()
