import base64
import os

script = """import sqlite3
import json
import urllib.request
import os

print("Downloading geoip.dat...")
urllib.request.urlretrieve("https://raw.githubusercontent.com/runetfreedom/russia-v2ray-rules-dat/release/geoip.dat", "/opt/awg-gate/3x-ui/xray/geoip.dat")

print("Downloading geosite.dat...")
urllib.request.urlretrieve("https://raw.githubusercontent.com/runetfreedom/russia-v2ray-rules-dat/release/geosite.dat", "/opt/awg-gate/3x-ui/xray/geosite.dat")

print("Updating database...")
db_path = "/opt/awg-gate/3x-ui/db/x-ui.db"
conn = sqlite3.connect(db_path)
c = conn.cursor()

c.execute("SELECT value FROM settings WHERE key = 'xrayTemplateConfig'")
row = c.fetchone()
if row:
    config = json.loads(row[0])
    
    # Check if the rules already exist to prevent duplicates
    rules = config.get("routing", {}).get("rules", [])
    
    new_rules = [
        {
            "type": "field",
            "domain": ["ext:geosite.dat:ru-blocked", "ext:geosite.dat:ru-blocked-community"],
            "outboundTag": "outbound-kz1"
        },
        {
            "type": "field",
            "ip": ["ext:geoip.dat:ru-blocked", "ext:geoip.dat:ru-blocked-community"],
            "outboundTag": "outbound-kz1"
        }
    ]
    
    # We prepend the new rules so they evaluate before the catch-all or generic rules
    # First, let's remove them if they somehow exist (based on outboundTag and domain/ip)
    filtered_rules = []
    for r in rules:
        if "ext:geosite.dat:ru-blocked" in r.get("domain", []) or "ext:geoip.dat:ru-blocked" in r.get("ip", []):
            continue
        filtered_rules.append(r)
        
    final_rules = new_rules + filtered_rules
    config["routing"]["rules"] = final_rules
    
    new_config_str = json.dumps(config, indent=2)
    c.execute("UPDATE settings SET value = ? WHERE key = 'xrayTemplateConfig'", (new_config_str,))

conn.commit()
conn.close()
print("Done!")
"""

b64 = base64.b64encode(script.encode()).decode()

cmd = f"echo '{b64}' | base64 -d > /opt/awg-gate/update_geo.py && python3 /opt/awg-gate/update_geo.py && rm /opt/awg-gate/update_geo.py && cd /opt/awg-gate && docker compose restart 3x-ui"
os.system(f'python3 ssh_cmd.py "{cmd}"')
