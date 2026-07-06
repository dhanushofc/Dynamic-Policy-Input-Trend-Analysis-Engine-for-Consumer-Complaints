# Dynamic Policy Input & Trend Analysis Engine for Consumer Complaints

An AI-driven text analytics and trend-mining platform designed for Data Analytics and Policy Research (CEPD) workflows. This platform ingests unstructured consumer complaints, classifies them dynamically using local NLP heuristics (or optional Google Gemini API fallback), identifies time-series volume anomalies using statistical Z-score triggers, and visualizes insights in a premium, real-time glassmorphic web dashboard.

---

## ⚡ Key Features

*   **Real-Time NLP Classification**: Instantly categorizes complaints by **Department** (Banking, Telecom, etc.), **Category** (Billing, Fraud, etc.), and **Severity** (Low to Critical) on ingestion.
*   **Dynamic Policy Simulation Controls**: Interactive sliders in the sidebar allow policy researchers to adjust Z-score anomaly sensitivity and minimum daily spike volume triggers to filter statistical noise dynamically.
*   **Time-Series Anomaly Mining**: Plots daily volume counts on an interactive line chart, automatically highlighting statistical outlier dates (surges) with pulsing red nodes and detailed tooltips.
*   **Interactive Systemic Risk Heatmap**: A custom-drawn SVG cross-tab matrix illustrating average risk index metrics (Severity × Volume) across departments and categories, featuring instant inline metric card inspections on cell hover or click.
*   **Real-Time Log Filters**: A client-side search input allows analysts to query and filter matching ingested complaints instantly without making additional database requests.
*   **One-Click Excel/CSV Export**: Instantly exports SQL complaints records, including timestamps, auto-generated classification tags, resolution status, and complaint text, directly to a cleanly formatted CSV sheet.
*   **Persistent Anomaly Ledger**: Automatically records verified statistical volume anomalies to a local file (`anomalies.log`) with duplicate prevention rules, building a reliable long-term audit trail.
*   **Zero-Dependency Execution**: Built strictly using Python's standard libraries (`http.server`, `sqlite3`, `urllib.request`) and vanilla frontend (HTML, CSS, JS) to guarantee instant startup and zero setup overhead.

---

## 🛠️ Technology Stack

*   **Backend**: Python 3.x (Standard Libraries only: `http.server`, `sqlite3`, `json`, `math`, `re`, `urllib.request`).
*   **Database**: SQLite (built-in relational SQL engine).
*   **NLP Models**: Pure Python keyword-scoring Naive Bayes token classifier + optional REST integration with Google Gemini `gemini-1.5-flash` (zero external packages).
*   **Frontend**: Native HTML5, CSS3 (Glassmorphism layout design system, CSS Grid/Flexbox), and vanilla JavaScript.
*   **Visualization**: Chart.js loaded via a single CDN script tag + custom-drawn inline SVGs for the heatmap.

---

## 📂 Project Structure

```
├── app.py              # Main API server, HTTP static router, database setup, and NLP classification / anomaly engines
├── test_app.py         # Automated assert-based verification tests
├── index.html          # Web dashboard layout and structure
├── app.css             # Premium glassmorphism dark-mode styles and responsive grid layouts
├── app.js              # Fetch handlers, Chart.js setup, custom SVG heatmap builder, and real-time inputs
├── complaints.db       # Persistent SQLite database file (created on startup)
└── anomalies.log       # Log file recording detected volume spikes (created on first anomaly query)
```

---

## 🚦 Getting Started

### 1. Setup Environment
Clone or navigate to the project directory and create a Python virtual environment:
```cmd
# Create virtual environment
python -m venv .venv

# Activate on Windows
.venv\Scripts\activate
```

### 2. Start the Engine
Start the unbuffered Python server process:
```cmd
python -u app.py
```
*The server will initialize `complaints.db` and automatically seed a 30-day baseline of mock data (including injected telecom, banking, and utility spikes) if the database starts empty.*

### 3. Open the Dashboard
Navigate to the following address in your web browser:
👉 **[http://127.0.0.1:8000](http://127.0.0.1:8000)**

*(If `localhost` fails to connect due to local Windows IPv6 loopback resolving, explicitly load `127.0.0.1`).*

### 4. Optional: Enable Google Gemini API Classification
To upgrade the local classifier to Gemini's semantic model, start the server with your Google API Key:
```cmd
# Windows PowerShell
$env:GEMINI_API_KEY="your_api_key_here"
python -u app.py

# Windows Command Prompt
set GEMINI_API_KEY=your_api_key_here
python -u app.py
```
*If the API call fails due to rate limits or network issues, the engine silently falls back to the local keyword classifier to ensure uninterrupted service.*

---

## 🧪 Running Automated Tests

Run the assert-based test suite to verify classification weights, SQL structures, and Z-score outlier math:
```cmd
python test_app.py
```

---

## 📊 Under the Hood: Statistical Anomaly Detection

To detect systemic spikes on date \(t\), the engine pivots daily complaint counts for each Department \(D\) and Category \(C\), computes the historical moving average (\(\mu\)), and calculates the standard deviation (\(\sigma\)) of daily counts.

A date is flagged as a systemic risk anomaly if:
\[
\text{Daily Count}(t) \ge \text{Min Spike Volume} \quad \text{and} \quad \frac{\text{Daily Count}(t) - \mu}{\sigma} > \text{Z-Score Limit}
\]

These thresholds can be tuned in real-time using the range inputs in the sidebar.

---

## 🔌 API Reference

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Serves the main dashboard application page. |
| `/api/dashboard-stats` | `GET` | Returns cumulative stats, resolution progress, and department/category risk heatmap matrices. |
| `/api/complaints` | `GET` | Retrieves the 100 most recent complaint logs. |
| `/api/trends` | `GET` | Retrieves daily volume datasets and detected anomalies based on query parameters `z_threshold` and `min_volume`. |
| `/api/complaints` | `POST` | Ingests a new complaint text, runs NLP tags classification, inserts into SQLite, and returns the record. |
| `/api/complaints/resolve` | `POST` | Updates a complaint status flag to `Resolved`. |
| `/api/export-csv` | `GET` | Stream-downloads the entire database as an escaped CSV file attachment. |
| `/api/generate-mock` | `POST` | Seeds the database with 30 days of high-fidelity complaints, complete with pre-configured outlier spikes. |
