import os
import time
import sqlite3
import requests
from datetime import datetime, timezone
from eas_audio import build_full_eas_broadcast

DB_PATH = "eas_logs.db"
AUDIO_DIR = "static/recordings"
NWS_API_URL = "https://weather.gov"
USER_AGENT = "NationwideEASRecorder/1.0 (github-personal-project)"

# Maps common NWS Event names to 3-letter EAS SAME Event Codes
EVENT_TO_SAME = {
    "Tornado Warning": "TOR",
    "Tornado Watch": "TOA",
    "Severe Thunderstorm Warning": "SVR",
    "Severe Thunderstorm Watch": "SVA",
    "Flash Flood Warning": "FFW",
    "Flash Flood Watch": "FFA",
    "Flood Warning": "FLW",
    "Flood Watch": "FLA",
    "Winter Storm Warning": "WSW",
    "Winter Storm Watch": "WSA",
    "Blizzard Warning": "BZW",
    "Ice Storm Warning": "ISW",
    "High Wind Warning": "HWW",
    "High Wind Watch": "HWA",
    "Dust Storm Warning": "DSW",
    "Hurricane Warning": "HUW",
    "Hurricane Watch": "HUA",
    "Tropical Storm Warning": "TRW",
    "Tropical Storm Watch": "TRA",
    "Tsunami Warning": "TSW",
    "Tsunami Watch": "TSA",
    "Special Marine Warning": "SMW",
    "Civil Danger Warning": "CDW",
    "Civil Emergency Message": "CEM",
    "Shelter In Place Warning": "SPW",
    "Child Abduction Emergency": "CAE",
    "911 Telephone Outage Emergency": "TOE",
    "Required Weekly Test": "RWT",
    "Required Monthly Test": "RMT",
}

def init_db():
    os.makedirs(AUDIO_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id TEXT PRIMARY KEY,
            event TEXT,
            same_code TEXT,
            same_header TEXT,
            states TEXT,
            counties TEXT,
            headline TEXT,
            description TEXT,
            sent_time TEXT,
            audio_file TEXT
        )
    """)
    conn.commit()
    conn.close()

def alert_exists(alert_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT 1 FROM alerts WHERE id = ?", (alert_id,))
    exists = c.fetchone() is not None
    conn.close()
    return exists

def build_same_header(props):
    event = props.get("event", "Special Weather Statement")
    same_code = EVENT_TO_SAME.get(event, "SPS")

    # Extract 6-digit SAME/FIPS location codes (up to 31 per EAS spec)
    geocode = props.get("geocode", {})
    same_list = geocode.get("SAME", [])
    if not same_list:
        same_list = ["000000"]
    locations_str = "-".join(same_list[:31])

    # Calculate purge time (HHMM) and Julian timestamp (JJJHHMM)
    now_utc = datetime.now(timezone.utc)
    julian_str = now_utc.strftime("%j%H%M")
    purge_str = "0100"  # Default 1 hour valid duration

    header = f"ZCZC-WXR-{same_code}-{locations_str}+{purge_str}-{julian_str}-KWO35   -"
    return same_code, header

def extract_states(area_desc, geocode):
    # Pull 2-letter state abbreviations from UGC codes if available
    ugc_list = geocode.get("UGC", [])
    states = sorted(list({code[:2] for code in ugc_list if len(code) >= 2}))
    return ", ".join(states) if states else "US"

def process_new_alerts():
    headers = {"User-Agent": USER_AGENT, "Accept": "application/geo+json"}
    try:
        resp = requests.get(NWS_API_URL, headers=headers, timeout=20)
        if resp.status_code != 200:
            print(f"[NWS API] HTTP {resp.status_code}")
            return
        features = resp.json().get("features", [])
    except Exception as e:
        print(f"[NWS API Error] {e}")
        return

    new_count = 0
    for item in features:
        alert_id = item.get("id")
        if not alert_id or alert_exists(alert_id):
            continue

        props = item.get("properties", {})
        event = props.get("event", "Weather Alert")
        counties = props.get("areaDesc", "Unknown Area")
        headline = props.get("headline") or event
        description = props.get("description") or ""
        sent_time = props.get("sent", datetime.now(timezone.utc).isoformat())
        states = extract_states(counties, props.get("geocode", {}))

        same_code, same_header = build_same_header(props)

        # Build spoken script for DECtalk Paul
        spoken_text = (
            f"The National Weather Service has issued a {event} for {counties}. "
            f"{description}"
        )

        safe_filename = f"{int(time.time())}_{same_code}_{new_count}.wav"
        output_path = os.path.join(AUDIO_DIR, safe_filename)

        print(f"[NEW ALERT] {event} | {states} | Generating EAS audio...")
        try:
            build_full_eas_broadcast(same_header, spoken_text, output_path)
        except Exception as e:
            print(f"[Audio Build Error] {e}")
            safe_filename = ""

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""
            INSERT OR IGNORE INTO alerts
            (id, event, same_code, same_header, states, counties, headline, description, sent_time, audio_file)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            alert_id, event, same_code, same_header, states,
            counties, headline, description, sent_time, safe_filename
        ))
        conn.commit()
        conn.close()
        new_count += 1

        # Slight pause so DECtalk API isn't rate-limited on initial burst
        time.sleep(1.5)

    if new_count > 0:
        print(f"[Batch Complete] Logged {new_count} new alerts.")

def run_forever():
    init_db()
    print("=== 24/7 Nationwide NWR EAS Recorder Started ===")
    while True:
        process_new_alerts()
        time.sleep(30)

if __name__ == "__main__":
    run_forever()
