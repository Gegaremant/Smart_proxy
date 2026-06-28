import base64
import os

script = """import sqlite3
import json

db_path = "/opt/awg-gate/3x-ui/db/x-ui.db"
conn = sqlite3.connect(db_path)
c = conn.cursor()

c.execute("UPDATE settings SET value = 'socks5://127.0.0.1:10808' WHERE key = 'tgBotProxy'")
if c.rowcount == 0:
    c.execute("INSERT INTO settings (key, value) VALUES ('tgBotProxy', 'socks5://127.0.0.1:10808')")

c.execute("SELECT value FROM settings WHERE key = 'xrayTemplateConfig'")
row = c.fetchone()
if row:
    config = json.loads(row[0])
    exists = False
    for inbound in config.get("inbounds", []):
        if inbound.get("tag") == "internal-proxy":
            exists = True
            break
    
    if not exists:
        new_inbound = {
            "listen": "127.0.0.1",
            "port": 10808,
            "protocol": "socks",
            "settings": {
                "auth": "noauth",
                "udp": True,
                "ip": "127.0.0.1"
            },
            "sniffing": {
                "enabled": True,
                "destOverride": ["http", "tls"]
            },
            "tag": "internal-proxy"
        }
        config.setdefault("inbounds", []).append(new_inbound)
        new_config_str = json.dumps(config, indent=2)
        c.execute("UPDATE settings SET value = ? WHERE key = 'xrayTemplateConfig'", (new_config_str,))

conn.commit()
conn.close()
"""

b64 = base64.b64encode(script.encode()).decode()

cmd = f"echo '{b64}' | base64 -d > /opt/awg-gate/update_db.py && python3 /opt/awg-gate/update_db.py && rm /opt/awg-gate/update_db.py && cd /opt/awg-gate && docker compose restart 3x-ui"
os.system(f'python3 ssh_cmd.py "{cmd}"')
