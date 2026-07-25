# Enterprise Smart Proxy Gateway

[🇷🇺 Русский](README.ru.md) | [🇺🇸 English](README.md)

> [!NOTE]  
> **Экспериментальный проект:** Данная архитектура создана в качестве эксперимента по объединению территориально распределенных офисов предприятия в единую защищенную сеть. Система обеспечивает интеллектуальную маршрутизацию корпоративного трафика, предоставляя гибкий доступ к различным внутренним системам, расположенным в разных филиалах, на основе доменных имен.

Полностью готовое решение для развертывания собственного корпоративного VLESS шлюза с умной маршрутизацией трафика на основе доменов. Этот шлюз объединяет **AmneziaWG** (надежный WireGuard туннель), панель **3X-UI** (для управления ядром Xray) и **Nginx Proxy Manager (NPM)**. Такая архитектура позволяет бесшовно перенаправлять запросы к внутренним корпоративным ресурсам через соответствующие офисные узлы.

---

## 🏗 Архитектура
1. **Nginx Proxy Manager (NPM):** Принимает входящий трафик на портах 80 и 443, автоматически управляет SSL-сертификатами и безопасно проксирует WebSocket-соединения в ядро маршрутизации.
2. **Панель 3X-UI:** Централизованный интерфейс для управления ядром Xray. Создает точки входа (Inbound) для подключения клиентов (сотрудников) и интеллектуально распределяет трафик по узлам филиалов.
3. **Узлы AmneziaWG + Microsocks:** Docker-контейнеры подключаются к удаленным сетям филиалов. Внутри каждого контейнера поднят локальный легковесный SOCKS5-прокси (Microsocks) на порту `1080`.
4. **Умная маршрутизация:** Xray анализирует домен назначения и отправляет трафик по заданным правилам (например, трафик для CRM системы идет через Узел 1, а для ERP - через Узел 2).

---

## 🛠 Требования
- **Сервер:** Linux-сервер (Ubuntu 20.04+ или Debian 11+).
- **Домен:** Минимум одно доменное имя (например, `gateway.yourcompany.com`).
- **Конфигурации:** Рабочие файлы конфигурации AmneziaWG/WireGuard (`wg0.conf`) для связи с филиалами.

---

## 🚀 Пошаговое развертывание (с нуля)

### Шаг 1: Установка Docker и подготовка сервера
Подключитесь к вашему Linux-серверу по SSH и установите Docker:

```bash
# Обновляем пакеты
sudo apt update && sudo apt upgrade -y
sudo apt install curl git nano -y

# Устанавливаем Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo systemctl enable docker && sudo systemctl start docker
```

> [!IMPORTANT]
> **Создание файла подкачки (Swap):** Если ваш сервер имеет менее 2 ГБ оперативной памяти, компиляция ядра AmneziaWG может вызвать нехватку памяти (OOM) и переход сервера в Emergency Mode. Обязательно создайте Swap:
> ```bash
> fallocate -l 2G /swapfile
> chmod 600 /swapfile
> mkswap /swapfile
> swapon /swapfile
> echo '/swapfile none swap sw 0 0' | tee -a /etc/fstab
> ```

### Шаг 2: Подготовка структуры папок
```bash
mkdir -p /opt/awg-gate
cd /opt/awg-gate
mkdir -p 3x-ui/db 3x-ui/xray npm/data npm/letsencrypt custom-services.d
mkdir -p awg-node-1 awg-node-2
```

### Шаг 3: Добавление конфигураций маршрутов
Положите конфигурационные файлы туннелей `wg0.conf` в папки узлов (`/opt/awg-gate/awg-node-1/wg0.conf` и т.д.). Убедитесь, что в них нет пустых параметров обфускации (например, пустых `I2 = `).

### Шаг 4: Скрипт запуска Microsocks
Создайте скрипт `run` для легковесного прокси-сервера (заменил Dante для снижения нагрузки на CPU).
```bash
cat << 'EOF' > /opt/awg-gate/custom-services.d/run
#!/bin/sh
echo "=== Запуск прокси-сервера Microsocks ==="
exec microsocks -p 1080
EOF
chmod +x /opt/awg-gate/custom-services.d/run
```

### Шаг 5: Dockerfile
Создайте `Dockerfile` в `/opt/awg-gate/`:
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

### Шаг 6: Манифест Docker Compose
Создайте `docker-compose.yml`:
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
*(Важно: наличие `tmpfs` предотвращает падения `s6-overlay` из-за блокировки файловой системы в Read-Only)*

### Шаг 7: Запуск инфраструктуры
```bash
cd /opt/awg-gate
docker compose up -d --build
```

---

## ⚙️ Шаг 8: Настройка Nginx Proxy Manager (NPM)
1. Откройте панель: `http://<IP_СЕРВЕРА>:81` (логин: `admin@example.com`, пароль: `changeme`).
2. Создайте **Proxy Host**: `gateway.yourcompany.com`, укажите схему `http`, хост `3x-ui`, порт `59305`. Включите **Websockets Support**.
3. Выпустите сертификат на вкладке SSL.

---

## 🎛 Шаг 9: Настройка маршрутизатора (3X-UI)
1. Откройте панель по `http://<IP_СЕРВЕРА>:22053`.
2. Создайте Inbound (VLESS, Port `59305`, Network `ws`, Path `/enterprise-route/`, TLS `none`).
3. В **Настройках панели** -> **Конфигурации Xray** (Расширенный шаблон) настройте маршрутизацию:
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

## 🔄 Шаг 10: Скрипты администрирования
В директории `scripts/` представлены полезные утилиты для DevOps инженеров:
- `migrate.sh` — Автоматизирует безопасную миграцию баз данных и конфигураций со старого шлюза на новый с помощью `rsync`.
- `update.sh` — Безопасно обновляет ядро маршрутизации и контейнеры до актуальных версий с минимальным простоем.
