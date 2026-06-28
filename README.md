# Smart VLESS Proxy Gateway

[🇷🇺 Русский](README.ru.md) | [🇺🇸 English](README.md)

> [!NOTE]  
> **Disclaimer:** This project was created for the needs of geographically distributed office networks that require smart domain-level routing for user convenience. All materials were created in free time purely for research purposes. The author is not responsible for the application or use of the provided materials.

A complete, turnkey solution for deploying a self-hosted VLESS proxy server with intelligent domain-based traffic routing. This gateway seamlessly combines **AmneziaWG** (obfuscated WireGuard), **3X-UI** (Xray management panel), and **Nginx Proxy Manager (NPM)** to route specific traffic (e.g., blocked websites, regional services) through different VPN endpoints, while keeping domestic traffic direct.

---

## 🏗 Architecture
1. **Nginx Proxy Manager (NPM):** Handles incoming web traffic on ports 80/443, manages Let's Encrypt SSL certificates automatically, and securely proxies WebSocket traffic to the 3x-ui core.
2. **3X-UI Panel:** A centralized Xray core management interface. It provides VLESS client endpoints and intelligently routes incoming traffic to the appropriate SOCKS5 node based on custom domain rules.
3. **AmneziaWG + Dante SOCKS5 Nodes:** Multiple Docker containers connect to various VPN providers using `amneziawg-go`. Each container exposes a local Dante SOCKS5 proxy on port `1080`.
4. **Smart Routing:** Xray sniffs the destination domain and forwards the traffic. For example:
   - `*.ru` domains ➔ VPN Node 1
   - `chatgpt.com`, `instagram.com` ➔ VPN Node 2
   - `example.com` ➔ VPN Node 3

---

## 🛠 Prerequisites
- **Server:** A clean Linux server (Ubuntu 20.04+ or Debian 11+).
- **Domains:** At least one domain name pointing to your server's IP (e.g., `vpn.yourdomain.com`).
- **VPN Configs:** Active AmneziaWG/WireGuard configurations (`wg0.conf`) from your VPN providers.

---

## 🚀 Step-by-Step Deployment Guide (From Scratch)

### Step 1: Install Docker and Docker Compose
Connect to your bare Linux server via SSH and install Docker:

```bash
# Update packages and install prerequisites
sudo apt update && sudo apt upgrade -y
sudo apt install curl git nano -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Enable Docker on boot
sudo systemctl enable docker
sudo systemctl start docker
```

### Step 2: Prepare the Directory Structure
Create the project directory and necessary folders on your server:

```bash
mkdir -p /opt/awg-gate
cd /opt/awg-gate

# Create folders for 3x-ui and NPM data
mkdir -p 3x-ui/db 3x-ui/xray
mkdir -p npm/data npm/letsencrypt
mkdir -p custom-services.d

# Create folders for your VPN endpoints (example: Node 1 and Node 2)
mkdir -p awg-node-1 awg-node-2
```

### Step 3: Add AmneziaWG Configurations
Place your `wg0.conf` files into their respective endpoint directories (`/opt/awg-gate/awg-node-1/wg0.conf`, etc.).

> [!WARNING]
> **Critical AmneziaWG Fix:** Ensure your `wg0.conf` files do not contain empty obfuscation parameters (`I2 = `, `I3 = `, etc.). Empty values will crash `amneziawg-go` and break the tunnel. Remove these lines completely if they are empty.

### Step 4: Dante Proxy Startup Script
Create the `run` script for `s6-overlay` to start Dante inside the VPN containers.

```bash
cat << 'EOF' > /opt/awg-gate/custom-services.d/run
#!/bin/sh
echo "=== Starting Dante SOCKS5 Proxy ==="
exec sockd -f /etc/sockd.conf
EOF

chmod +x /opt/awg-gate/custom-services.d/run
```

### Step 5: Dockerfile
Create a `Dockerfile` in `/opt/awg-gate/` to build the custom `linuxserver/wireguard` image with AmneziaWG and Dante integrated:

```dockerfile
FROM golang:1.24-alpine AS builder
RUN apk add --no-cache git make build-base bash
RUN git clone https://github.com/amnezia-vpn/amneziawg-go.git /build-go
WORKDIR /build-go
RUN go build -v -o /amneziawg-go
RUN git clone https://github.com/amnezia-vpn/amneziawg-tools.git /build-tools
WORKDIR /build-tools/src
RUN make && make install

FROM linuxserver/wireguard:latest
RUN apk add --no-cache dante-server
COPY --from=builder /amneziawg-go /usr/bin/amneziawg-go
COPY --from=builder /usr/bin/wg /usr/bin/awg
COPY --from=builder /usr/bin/wg-quick /usr/bin/awg-quick
RUN chmod +x /usr/bin/amneziawg-go /usr/bin/awg /usr/bin/awg-quick && \
    ln -sf /usr/bin/awg-quick /usr/bin/wg-quick && \
    ln -sf /usr/bin/awg /usr/bin/wg && \
    ln -sf /usr/bin/amneziawg-go /usr/bin/wireguard-go

RUN echo 'logoutput: stderr' > /etc/sockd.conf && \
    echo 'internal: 0.0.0.0 port = 1080' >> /etc/sockd.conf && \
    echo 'external: wg0' >> /etc/sockd.conf && \
    echo 'socksmethod: none' >> /etc/sockd.conf && \
    echo 'clientmethod: none' >> /etc/sockd.conf && \
    echo 'client pass { from: 0.0.0.0/0 to: 0.0.0.0/0 log: connect disconnect }' >> /etc/sockd.conf && \
    echo 'socks pass { from: 0.0.0.0/0 to: 0.0.0.0/0 log: connect disconnect }' >> /etc/sockd.conf
```

### Step 6: Docker Compose Manifest
Create `docker-compose.yml` in `/opt/awg-gate/`. This manifest includes the VPN nodes, the 3x-ui panel, and Nginx Proxy Manager.

```yaml
services:
  # Nginx Proxy Manager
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

  # 3X-UI Panel
  3x-ui:
    image: ghcr.io/mhsanaei/3x-ui:v3.4.1
    container_name: 3x-ui
    volumes:
      - ./3x-ui/xray:/etc/xray
      - ./3x-ui/db:/etc/x-ui
    ports:
      - "22053:22053"   # Web UI (Optional, can be proxied via NPM)
      - "59305:59305"   # VLESS Inbound Port (Fallback for direct IP connection)
    restart: always
    networks:
      - awg-net
    depends_on:
      - awg-node-1

  # VPN Node 1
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
    environment:
      - PUID=1000
      - PGID=1000
      - TZ=Europe/Moscow
      - WG_QUICK_USERSPACE_IMPLEMENTATION=amneziawg-go
      - WITH_WG=true
    restart: always
    networks:
      - awg-net

  # VPN Node 2
  awg-node-2:
    build: .
    container_name: awg-node-2
    privileged: true
    cap_add:
      - NET_ADMIN
      - SYS_MODULE
    devices:
      - /dev/net/tun:/dev/net/tun
    volumes:
      - ./awg-node-2/wg0.conf:/config/wg0.conf:ro
      - ./custom-services.d:/custom-services.d:ro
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

### Step 7: Launch the Stack
```bash
cd /opt/awg-gate
docker compose up -d --build
```

---

## ⚙️ Step 8: Configure Nginx Proxy Manager (NPM)
NPM will handle SSL termination so your VLESS traffic is securely wrapped in WSS (WebSocket Secure) over standard port 443.

1. Access the NPM panel in your browser: `http://<SERVER_IP>:81`
2. Login with default credentials:
   - **Email:** `admin@example.com`
   - **Password:** `changeme`
   - *(Change your credentials immediately upon login!)*
3. **Create a Proxy Host for VLESS Traffic:**
   - Go to **Hosts** -> **Proxy Hosts** -> **Add Proxy Host**.
   - **Domain Names:** `vpn.yourdomain.com` (Ensure your DNS A record points to your server's IP).
   - **Scheme:** `http`
   - **Forward Hostname / IP:** `3x-ui` (Using Docker's internal DNS).
   - **Forward Port:** `59305`
   - **Cache Assets:** Off
   - **Block Common Exploits:** On
   - **Websockets Support:** **ON** *(CRITICAL: Must be enabled for VLESS over WebSocket!)*
4. **SSL Settings for the Proxy Host:**
   - Switch to the **SSL** tab.
   - SSL Certificate: **Request a new SSL Certificate**.
   - Check **Force SSL**, **HTTP/2 Support**, and **HSTS Enabled**.
   - Agree to Let's Encrypt Terms and click **Save**.

---

## 🎛 Step 9: Configure 3X-UI Panel
1. Access the 3X-UI panel at `http://<SERVER_IP>:22053` (default login: `admin` / `admin`).
2. **Create Inbound (VLESS Endpoint):**
   - Go to **Inbounds** -> **Add Inbound**.
   - **Protocol:** `vless`
   - **Port:** `59305`
   - **Network:** `ws` (WebSocket)
   - **Path:** `/smart-vless/`
   - **TLS:** `none` *(Do NOT enable TLS here, because Nginx Proxy Manager already encrypts the traffic on port 443! 3X-UI only needs to expect raw HTTP WebSocket).*
   - Save and Add Client.
3. **Xray Configuration (Smart Routing):**
   - Go to **Panel Settings** (Настройки панели) -> **Xray Configuration** (Конфигурации Xray) -> **Advanced Template** (Расширенный шаблон).
   - Update your JSON configuration. Put your `outbounds` (pointing to your VPN node containers) in the `outbounds` block, and setup `routing` rules in the `routing` block.

Example JSON configuration for the Advanced Template:
```json
{
  "outbounds": [
    {
      "tag": "outbound-node-1",
      "protocol": "socks",
      "settings": { "servers": [{ "address": "awg-node-1", "port": 1080 }] }
    },
    {
      "tag": "outbound-node-2",
      "protocol": "socks",
      "settings": { "servers": [{ "address": "awg-node-2", "port": 1080 }] }
    }
  ],
  "routing": {
    "domainStrategy": "AsIs",
    "rules": [
      {
        "type": "field",
        "domain": ["instagram.com", "chatgpt.com", "openai.com"],
        "outboundTag": "outbound-node-2"
      },
      {
        "type": "field",
        "domain": [".ru"],
        "outboundTag": "outbound-node-1"
      }
    ]
  }
}
```
*Click **Save** and **Restart Panel** for changes to apply.*

---

## 📱 Step 10: Client Configuration
To connect to your Smart VLESS Gateway, download a compatible client:
- **Windows:** [v2rayN](https://github.com/2dust/v2rayN) or [Nekoray](https://github.com/MatsuriDayo/nekoray)
- **Android:** [v2rayNG](https://github.com/2dust/v2rayNG)
- **iOS:** FoXray or Vultr
- **macOS:** V2RayXS or Nekoray

### Manual Client Settings
Create a new VLESS profile in your client with the following settings:
- **Alias (Remarks):** `Smart-Gateway`
- **Address:** `vpn.yourdomain.com` *(The domain you set in Nginx Proxy Manager)*
- **Port:** `443` *(Because we are connecting through NPM via HTTPS)*
- **UUID(id):** *(Copy your client UUID from the 3X-UI Inbounds page)*
- **Encryption:** `none`
- **Transport protocol (network):** `ws`
- **Path:** `/smart-vless/` *(Matches the inbound path)*
- **Host / SNI:** `vpn.yourdomain.com`
- **TLS:** `tls` *(Enable TLS on the client side so it encrypts traffic to Nginx)*
- **ALPN:** leave blank or `h2,http/1.1`

Connect and enjoy your smart-routed traffic!

---

## 🛜 Router Configuration

If you want to connect your entire home or office network to the Smart-Proxy gateway, you can configure your router directly. Since standard router firmware usually doesn't support VLESS, we have prepared specific step-by-step guides for popular advanced routers:

- [**MikroTik (RouterOS v7)**](microtic.config.md): How to use the built-in Container (Docker) feature to run a transparent Xray client inside your MikroTik.
- [**OpenWrt**](openwrt.config.md): How to install and configure `luci-app-passwall` or `OpenClash` for powerful, network-wide split tunneling.

---

## 🚀 Bonus: Client-Side Routing (Split Tunneling)
By default, the setup above uses **Server-Side Routing**. This means all your traffic goes to your proxy server first, and the server decides which VPN node to send it to.

If you want to save server bandwidth and reduce latency for domestic websites (e.g., so that local sites don't go through the proxy at all), you should configure **Client-Side Routing**.

### Can I embed routing rules in a VLESS link?
**No.** A standard `vless://` link only contains connection parameters. It cannot carry routing rules. 

### How to configure it:
**1. Manual Setup in Client (Hiddify, v2rayN, etc.):**
You can configure your client app to bypass the proxy for domestic sites.
- **In Hiddify:** Go to Settings -> Routing -> Custom Rules. Under **Direct**, add `geosite:ru`, `geoip:ru`, or specific domains like `.ru`.
- **In v2rayN:** Go to Settings -> Routing Setting and add your domestic `geosite` and `geoip` to the direct rules.

**2. Subscription Profiles (Advanced):**
If you are providing access to other users and don't want them to configure this manually, you should distribute a **Subscription Profile** instead of a raw VLESS link.
You can host a JSON (Sing-box) or YAML (Clash) configuration file on a simple web server. This file will contain both your VLESS server connection details and pre-configured routing rules (setting domestic sites to `direct`).

