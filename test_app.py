import os
import sqlite3
import math
from datetime import datetime

# Import components from app.py
from app import classify_text, run_anomaly_detection, DB_FILE, DEPARTMENTS, CATEGORIES

def test_nlp_classification():
    print("Testing NLP Classification...")
    
    # Test 1: Banking Fraud
    text_banking_fraud = "I noticed a fraudulent transaction of $200 on my credit card last night. My account details might be stolen."
    dept, cat, sev = classify_text(text_banking_fraud)
    assert dept == "Banking", f"Expected Banking, got {dept}"
    assert cat == "Fraud/Security", f"Expected Fraud/Security, got {cat}"
    assert sev in ["High", "Critical"], f"Expected High or Critical severity, got {sev}"
    
    # Test 2: Telecom Service Quality Outage
    text_telecom_outage = "There has been an outage and no signal on my cellular service since morning."
    dept, cat, sev = classify_text(text_telecom_outage)
    assert dept == "Telecom", f"Expected Telecom, got {dept}"
    assert cat == "Service Quality", f"Expected Service Quality, got {cat}"
    assert sev in ["High", "Critical"], f"Expected High or Critical severity, got {sev}"

    # Test 3: Utilities Billing
    text_utilities_billing = "My water utility invoice is triple the amount it should be. The meter billing is incorrect."
    dept, cat, sev = classify_text(text_utilities_billing)
    assert dept == "Utilities", f"Expected Utilities, got {dept}"
    assert cat == "Billing", f"Expected Billing, got {cat}"
    
    print("OK: NLP Classification tests passed.")

def test_database_and_anomalies():
    print("Testing Database operations and Anomaly Detection...")
    
    # Use a temporary database file for isolation
    test_db = "test_complaints.db"
    import app
    # Override global DB_FILE in app module
    app.DB_FILE = test_db
    
    # Initialize DB
    app.init_db()
    
    conn = sqlite3.connect(test_db)
    cursor = conn.cursor()
    
    # Check that database is empty
    cursor.execute("SELECT COUNT(*) FROM complaints")
    assert cursor.fetchone()[0] == 0, "DB should start empty."
    
    # Seed nominal counts (e.g. 1 complaint per day for 10 days for Telecom Billing)
    # This sets a stable mean of 1, variance 0
    records = []
    for day in range(10):
        timestamp = f"2026-06-{day+1:02d} 12:00:00"
        records.append(("Normal utility bill inquiry.", "Utilities", "Billing", "Low", timestamp, "Pending"))
        
    # Inject a SPIKE on day 11 (e.g. 10 complaints in one day)
    # Expected: count = 10, mean = (9*1 + 10)/10 = 1.9, std_dev = sqrt(sum((x-mean)^2)/10) = ... Z-score > 2.0
    for _ in range(10):
        records.append(("Sudden massive explosion in electric bill charging!", "Utilities", "Billing", "High", "2026-06-11 14:00:00", "Pending"))
        
    cursor.executemany("""
        INSERT INTO complaints (text, department, category, severity, timestamp, status)
        VALUES (?, ?, ?, ?, ?, ?)
    """, records)
    conn.commit()
    conn.close()
    
    # Run anomaly detection
    anomalies = app.run_anomaly_detection()
    
    # Verify spike is detected
    assert len(anomalies) > 0, "Should detect at least one anomaly spike"
    
    utilities_anomalies = [a for a in anomalies if a["department"] == "Utilities" and a["category"] == "Billing"]
    assert len(utilities_anomalies) > 0, "Utilities Billing anomaly not detected"
    
    spike = utilities_anomalies[0]
    assert spike["date"] == "2026-06-11", f"Expected anomaly on 2026-06-11, got {spike['date']}"
    assert spike["volume"] == 10, f"Expected volume 10, got {spike['volume']}"
    assert spike["z_score"] > 2.0, f"Expected Z-score > 2.0, got {spike['z_score']}"
    
    # Clean up test DB
    if os.path.exists(test_db):
        os.remove(test_db)
        
    print("OK: Database and Anomaly Detection tests passed.")

if __name__ == "__main__":
    try:
        test_nlp_classification()
        test_database_and_anomalies()
        print("\nAll automated checks completed successfully!")
    except AssertionError as e:
        print(f"\n[FAIL] Test verification failed: {e}")
        exit(1)
