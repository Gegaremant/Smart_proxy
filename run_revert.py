import base64
import os

script = """import sqlite3
import json

db_path = "/opt/awg-gate/3x-ui/db/x-ui.db"
conn = sqlite3.connect(db_path)
c = conn.cursor()

c.execute("SELECT value FROM settings WHERE key = 'xrayTemplateConfig'")
row = c.fetchone()
if row:
    config = json.loads(row[0])
    
    rules = config.get("routing", {}).get("rules", [])
    
    # Filter out the rules we added
    filtered_rules = []
    for r in rules:
        if "ext:geosite.dat:ru-blocked" in r.get("domain", []) or "ext:geoip.dat:ru-blocked" in r.get("ip", []):
            continue
        filtered_rules.append(r)
        
    config["routing"]["rules"] = filtered_rules
    
    new_config_str = json.dumps(config, indent=2)
    c.execute("UPDATE settings SET value = ? WHERE key = 'xrayTemplateConfig'", (new_config_str,))

conn.commit()
conn.close()
print("Rules reverted!")
"""

b64 = base64.b64encode(script.encode()).decode()

cmd = f"echo '{b64}' | base64 -d > /opt/awg-gate/revert_geo.py && python3 /opt/awg-gate/revert_geo.py && rm /opt/awg-gate/revert_geo.py && cd /opt/awg-gate && docker compose restart 3x-ui"
os.system(f'python3 ssh_cmd.py "{cmd}"')
