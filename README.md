# Enterprise Smart Proxy Gateway

[🇷🇺 Русский](README.ru.md) | [🇺🇸 English](README.md)

> [!NOTE]  
> **Experimental Project:** This architecture was created as an experiment to connect distributed enterprise offices into a single secure network. The system provides intelligent routing of corporate traffic, allowing flexible domain-based access to internal systems located in different branches.

A fully prepared solution for deploying your own corporate VLESS gateway with smart domain-based traffic routing. This gateway combines **AmneziaWG** (a reliable WireGuard tunnel), the **3X-UI** panel (to manage the Xray core), and **Nginx Proxy Manager (NPM)**. This architecture allows seamless redirection of requests to internal corporate resources through respective office nodes.

---

## 🏗 Architecture
1. **Nginx Proxy Manager (NPM):** Handles incoming traffic on ports 80 and 443, automatically manages SSL certificates, and securely proxies WebSocket connections to the routing core.
2. **3X-UI Panel:** A centralized interface for managing the Xray core. It creates entry points (Inbounds) for connecting clients (employees) and intelligently distributes traffic across branch nodes.
3. **AmneziaWG + Microsocks Nodes:** Docker containers connect to remote branch networks. Inside each container, a lightweight local SOCKS5 proxy (Microsocks) runs on port `1080`.
4. **Smart Routing:** Xray analyzes the destination domain and routes the traffic according to predefined rules (e.g., CRM traffic goes through Node 1, ERP traffic through Node 2).

---

## 🛠 Requirements
- **Server:** A Linux server (Ubuntu 20.04+ or Debian 11+).
- **Domain:** At least one domain name (e.g., `gateway.yourcompany.com`).
- **Configurations:** Working AmneziaWG/WireGuard configurations (`wg0.conf`) to connect to branches.

---

## 🚀 Step-by-Step Deployment

### Step 1: Install Docker and Prepare the Server
Connect to your Linux server via SSH and install Docker:

```bash
# Update packages
sudo apt update && sudo apt upgrade -y
sudo apt install curl git nano -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo systemctl enable docker && sudo systemctl start docker
```

> [!IMPORTANT]
> **Create a Swap file:** If your server has less than 2 GB of RAM, compiling the AmneziaWG core might cause an Out-Of-Memory (OOM) error and put the server into Emergency Mode. You must create a Swap file:
> ```bash
> fallocate -l 2G /swapfile
> chmod 600 /swapfile
> mkswap /swapfile
> swapon /swapfile
> echo '/swapfile none swap sw 0 0' | tee -a /etc/fstab
> ```

### Step 2: Prepare Folder Structure
```bash
mkdir -p /opt/awg-gate
cd /opt/awg-gate
mkdir -p 3x-ui/db 3x-ui/xray npm/data npm/letsencrypt custom-services.d
mkdir -p awg-node-1 awg-node-2
```

### Step 3: Add Routing Configurations
Place your tunnel configuration files (`wg0.conf`) into the node folders (`/opt/awg-gate/awg-node-1/wg0.conf`, etc.). Make sure there are no empty obfuscation parameters (like empty `I2 = `).

### Step 4: Microsocks Startup Script
Create a `run` script for the lightweight proxy server (replaced Dante to reduce CPU load).
```bash
cat << 'EOF' > /opt/awg-gate/custom-services.d/run
#!/bin/sh
echo "=== Starting Microsocks Proxy Server ==="
exec microsocks -p 1080
EOF
chmod +x /opt/awg-gate/custom-services.d/run
```

### Step 5: Dockerfile
Create a `Dockerfile` in `/opt/awg-gate/`:
```dockerfile
FROM golang:alpine AS builder
RUN apk add --no-cache git make build-base bash
RUN git clone https://github.com/amnezia-vpn/amneziawg-go.git /build-go
WORKDIR /build-go
RUN go build -v -o /amneziawg-go
RUN git clone https://github.com/amnezia-vpn/amneziawg-tools.git /build-tools
WORKDIR /build-tools/src
RUN make && make install

FROM linuxserver/wireguard:latest
RUN apk add --no-cache microsocks
COPY --from=builder /amneziawg-go /usr/bin/amneziawg-go
COPY --from=builder /usr/bin/wg /usr/bin/awg
COPY --from=builder /usr/bin/wg-quick /usr/bin/awg-quick
RUN chmod +x /usr/bin/amneziawg-go /usr/bin/awg /usr/bin/awg-quick && \
    ln -sf /usr/bin/awg-quick /usr/bin/wg-quick && \
    ln -sf /usr/bin/awg /usr/bin/wg && \
    ln -sf /usr/bin/amneziawg-go /usr/bin/wireguard-go
```

### Step 6: Docker Compose Manifest
Create `docker-compose.yml`:
```yaml
services:
  npm:
    image: 'jc21/nginx-proxy-manager:latest'
    container_name: npm
    restart: always
    ports:
      - '80:80'
      - '443:443'
      - '81:81'
    volumes:
      - ./npm/data:/data
      - ./npm/letsencrypt:/etc/letsencrypt
    networks:
      - awg-net

  3x-ui:
    image: ghcr.io/mhsanaei/3x-ui:latest
    container_name: 3x-ui
    volumes:
      - ./3x-ui/xray:/etc/xray
      - ./3x-ui/db:/etc/x-ui
    ports:
      - "22053:22053"
      - "59305:59305"
    restart: always
    networks:
      - awg-net
    depends_on:
      - awg-node-1

  awg-node-1:
    build: .
    container_name: awg-node-1
    privileged: true
    cap_add:
      - NET_ADMIN
      - SYS_MODULE
    devices:
      - /dev/net/tun:/dev/net/tun
    volumes:
      - ./awg-node-1/wg0.conf:/config/wg0.conf:ro
      - ./custom-services.d:/custom-services.d:ro
    tmpfs:
      - /run
      - /tmp
    environment:
      - PUID=1000
      - PGID=1000
      - TZ=Europe/Moscow
      - WG_QUICK_USERSPACE_IMPLEMENTATION=amneziawg-go
      - WITH_WG=true
    restart: always
    networks:
      - awg-net

networks:
  awg-net:
    driver: bridge
```
*(Important: the `tmpfs` mounts prevent `s6-overlay` from crashing due to a Read-Only file system block)*

### Step 7: Launch the Infrastructure
```bash
cd /opt/awg-gate
docker compose up -d --build
```

---

## ⚙️ Step 8: Configure Nginx Proxy Manager (NPM)
1. Open the panel: `http://<SERVER_IP>:81` (login: `admin@example.com`, password: `changeme`).
2. Create a **Proxy Host**: `gateway.yourcompany.com`, scheme `http`, forward host `3x-ui`, port `59305`. Enable **Websockets Support**.
3. Request an SSL certificate in the SSL tab.

---

## 🎛 Step 9: Configure the Routing Core (3X-UI)
1. Open the panel at `http://<SERVER_IP>:22053`.
2. Create an Inbound (VLESS, Port `59305`, Network `ws`, Path `/enterprise-route/`, TLS `none`).
3. Under **Panel Settings** -> **Xray Configurations** (Advanced Template), configure the routing:
```json
{
  "outbounds": [
    {
      "tag": "office-node-1",
      "protocol": "socks",
      "settings": { "servers": [{ "address": "awg-node-1", "port": 1080 }] }
    }
  ],
  "routing": {
    "domainStrategy": "AsIs",
    "rules": [
      {
        "type": "field",
        "domain": ["crm.yourcompany.local"],
        "outboundTag": "office-node-1"
      }
    ]
  }
}
```

---

## 🔄 Step 10: Administration Scripts
The `scripts/` directory contains useful utilities for DevOps engineers:
- `migrate.sh` — Automates secure migration of databases and configurations from an old gateway to a new one using `rsync`.
- `update.sh` — Safely updates the routing core and containers to the latest versions with minimal downtime.
