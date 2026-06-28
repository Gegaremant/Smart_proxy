# Smart VLESS Proxy Gateway

[🇷🇺 Русский](README.ru.md) | [🇺🇸 English](README.md)

> [!NOTE]  
> **Отказ от ответственности:** Проект создан для нужд территориально распределенных офисных сетей, которым требуется умная маршрутизация на уровне доменов для удобства пользователей. Все материалы созданы в свободное время исключительно в исследовательских целях. Автор не несет ответственности за применение выложенных материалов.

Полностью готовое решение для развертывания собственного VLESS прокси-сервера с умной маршрутизацией трафика на основе доменов. Этот шлюз объединяет **AmneziaWG** (WireGuard с обфускацией), панель **3X-UI** (для управления Xray) и **Nginx Proxy Manager (NPM)**. Такая архитектура позволяет пускать заблокированные ресурсы (Instagram, ChatGPT и т.д.) через разные VPN-серверы, а локальный трафик пускать напрямую или через другие узлы.

---

## 🏗 Архитектура
1. **Nginx Proxy Manager (NPM):** Принимает входящий веб-трафик на портах 80 и 443, автоматически управляет бесплатными SSL-сертификатами Let's Encrypt и безопасно проксирует WebSocket-соединения в ядро 3x-ui.
2. **Панель 3X-UI:** Централизованный интерфейс для управления ядром Xray. Создает точки входа (Inbound) для подключения клиентов (VLESS) и интеллектуально распределяет трафик по SOCKS5-узлам на основе ваших правил.
3. **Узлы AmneziaWG + Dante SOCKS5:** Docker-контейнеры подключаются к разным VPN-провайдерам с помощью `amneziawg-go`. Внутри каждого контейнера поднят локальный SOCKS5-прокси (Dante) на порту `1080`.
4. **Умная маршрутизация:** Xray "нюхает" домен назначения и отправляет трафик по правилам:
   - `*.ru` домены ➔ Узел VPN 1
   - `chatgpt.com`, `instagram.com` ➔ Узел VPN 2
   - `example.com` ➔ Узел VPN 3

---

## 🛠 Требования
- **Сервер:** Чистый Linux-сервер (Ubuntu 20.04+ или Debian 11+).
- **Домен:** Минимум одно доменное имя, А-запись которого направлена на IP вашего сервера (например, `vpn.yourdomain.com`).
- **VPN-конфиги:** Рабочие файлы конфигурации AmneziaWG/WireGuard (`wg0.conf`) от ваших провайдеров.

---

## 🚀 Пошаговое развертывание (с нуля)

### Шаг 1: Установка Docker и Docker Compose
Подключитесь к вашему голому Linux-серверу по SSH и установите Docker:

```bash
# Обновляем пакеты и ставим базовые утилиты
sudo apt update && sudo apt upgrade -y
sudo apt install curl git nano -y

# Устанавливаем Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Включаем автозапуск Docker
sudo systemctl enable docker
sudo systemctl start docker
```

### Шаг 2: Подготовка структуры папок
Создайте корневую директорию проекта и нужные папки:

```bash
mkdir -p /opt/awg-gate
cd /opt/awg-gate

# Папки для базы данных 3x-ui и данных NPM
mkdir -p 3x-ui/db 3x-ui/xray
mkdir -p npm/data npm/letsencrypt
mkdir -p custom-services.d

# Папки для ваших VPN-точек (например, Узел 1 и Узел 2)
mkdir -p awg-node-1 awg-node-2
```

### Шаг 3: Добавление конфигураций AmneziaWG
Положите ваши конфигурационные файлы `wg0.conf` в соответствующие папки (`/opt/awg-gate/awg-node-1/wg0.conf` и т.д.).

> [!WARNING]
> **Критический фикс AmneziaWG:** Убедитесь, что в ваших `wg0.conf` нет пустых параметров обфускации (`I2 = `, `I3 = ` и т.д.). Пустые значения гарантированно приводят к падению `amneziawg-go`. Обязательно удалите эти строки, если после знака равно ничего нет.

### Шаг 4: Скрипт запуска Dante-прокси
Создайте скрипт `run`, который запустит Dante внутри VPN-контейнеров через менеджер `s6-overlay`.

```bash
cat << 'EOF' > /opt/awg-gate/custom-services.d/run
#!/bin/sh
echo "=== Запуск прокси-сервера Dante ==="
exec sockd -f /etc/sockd.conf
EOF

chmod +x /opt/awg-gate/custom-services.d/run
```

### Шаг 5: Dockerfile
Создайте `Dockerfile` в корне проекта (`/opt/awg-gate/`), чтобы собрать кастомный образ `linuxserver/wireguard` с поддержкой AmneziaWG и Dante:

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

### Шаг 6: Манифест Docker Compose
Создайте `docker-compose.yml` в `/opt/awg-gate/`. В этом манифесте объединяются VPN-контейнеры, 3x-ui и Nginx Proxy Manager.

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

  # Панель 3X-UI
  3x-ui:
    image: ghcr.io/mhsanaei/3x-ui:v3.4.1
    container_name: 3x-ui
    volumes:
      - ./3x-ui/xray:/etc/xray
      - ./3x-ui/db:/etc/x-ui
    ports:
      - "22053:22053"   # Админка панели (можно закрыть и проксировать через NPM)
      - "59305:59305"   # Прямой порт VLESS (как резерв)
    restart: always
    networks:
      - awg-net
    depends_on:
      - awg-node-1

  # VPN-узел 1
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

  # VPN-узел 2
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

### Шаг 7: Запуск шлюза
```bash
cd /opt/awg-gate
docker compose up -d --build
```

---

## ⚙️ Шаг 8: Настройка Nginx Proxy Manager (NPM)
NPM берет на себя роль терминации SSL (получает сертификат). Это позволяет клиентам оборачивать VLESS в WSS (WebSocket Secure) на стандартном порту 443 без ручной возни с сертификатами в 3x-ui.

1. Откройте панель NPM в браузере: `http://<IP_СЕРВЕРА>:81`
2. Авторизуйтесь (данные по умолчанию):
   - **Email:** `admin@example.com`
   - **Пароль:** `changeme`
   - *(Обязательно смените их при первом входе!)*
3. **Создайте прокси-маршрут (Proxy Host) для VPN-трафика:**
   - Перейдите в **Hosts** -> **Proxy Hosts** -> **Add Proxy Host**.
   - **Domain Names:** `vpn.yourdomain.com` (убедитесь, что домен привязан к IP сервера).
   - **Scheme:** `http`
   - **Forward Hostname / IP:** `3x-ui` (Используем внутреннее DNS-имя Docker-контейнера).
   - **Forward Port:** `59305`
   - **Cache Assets:** Off
   - **Block Common Exploits:** On
   - **Websockets Support:** **ON** *(КРИТИЧЕСКИ ВАЖНО: без этой галочки WebSocket не пробросится!)*
4. **Выпуск SSL-сертификата:**
   - Перейдите на вкладку **SSL**.
   - SSL Certificate: выберите **Request a new SSL Certificate**.
   - Поставьте галочки **Force SSL**, **HTTP/2 Support**, **HSTS Enabled** и согласитесь с правилами Let's Encrypt.
   - Нажмите **Save**. NPM выпустит сертификат.

---

## 🎛 Шаг 9: Настройка панели 3X-UI
1. Откройте 3X-UI по адресу `http://<IP_СЕРВЕРА>:22053` (логин: `admin`, пароль: `admin`).
2. **Создание точки входа (Inbound):**
   - Перейдите в **Входящие (Inbounds)** -> **Добавить входящее (Add Inbound)**.
   - **Protocol:** `vless`
   - **Port:** `59305`
   - **Network:** `ws` (WebSocket)
   - **Path:** `/smart-vless/` (например)
   - **TLS:** `none` *(ОБЯЗАТЕЛЬНО `none`. Сертификатами занимается Nginx на 443 порту, поэтому 3X-UI должен слушать обычный HTTP WebSocket).*
   - Нажмите *Сохранить* и добавьте клиента.
3. **Настройка Xray (Умная маршрутизация):**
   - В левом меню перейдите в **Настройки панели** -> **Конфигурации Xray** -> вкладка **Расширенный шаблон**.
   - Вставьте JSON-конфигурацию ниже. Замените адреса контейнеров (`awg-node-1`) и правила маршрутизации под ваши нужды.

Пример JSON-конфигурации для Расширенного шаблона:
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
*Нажмите **Сохранить** и **Перезапустите панель**, чтобы новые маршруты активировались.*

---

## 📱 Шаг 10: Настройка клиента
Для подключения к нашему умному VLESS-шлюзу скачайте клиент:
- **Windows:** [v2rayN](https://github.com/2dust/v2rayN) или [Nekoray](https://github.com/MatsuriDayo/nekoray)
- **Android:** [v2rayNG](https://github.com/2dust/v2rayNG)
- **iOS:** FoXray или Vultr
- **macOS:** V2RayXS или Nekoray

### Параметры ручной настройки (на примере v2rayN):
Создайте новый профиль VLESS и заполните поля следующим образом:
- **Alias (Remarks):** `Smart-Gateway`
- **Address:** `vpn.yourdomain.com` *(Домен, который вы указали в Nginx Proxy Manager)*
- **Port:** `443` *(Так как мы подключаемся через Nginx по HTTPS)*
- **UUID(id):** *(Скопируйте UUID клиента из вкладки Входящие панели 3X-UI)*
- **Encryption:** `none`
- **Transport protocol (network):** `ws`
- **Path:** `/smart-vless/` *(Точно такой же путь, как в Inbounds панели)*
- **Host / SNI:** `vpn.yourdomain.com`
- **TLS:** `tls` *(Включаем на клиенте, чтобы трафик до Nginx шел зашифрованным)*
- **ALPN:** оставить пустым или вписать `h2,http/1.1`

Сохраните настройки, выберите профиль и активируйте подключение. Ваш умный роутинг трафика готов к работе!

---

## 🛜 Настройка роутеров (Домашняя сеть)

Если вы хотите завернуть в умный прокси сразу весь свой дом или офис, вам нужно настроить подключение прямо на вашем маршрутизаторе. Так как стандартные прошивки обычно не умеют работать с протоколом VLESS "из коробки", мы подготовили отдельные пошаговые инструкции для продвинутых роутеров:

- [**MikroTik (RouterOS v7)**](microtic.config.md): Настройка прозрачного Xray-клиента внутри самого роутера с использованием встроенной функции Container (Docker).
- [**OpenWrt**](openwrt.config.md): Настройка роутера с прошивкой OpenWrt через плагины `luci-app-passwall` или `OpenClash`.

---

## 🚀 Бонус: Клиентская маршрутизация (Split Tunneling)
По умолчанию в нашей архитектуре настроена **серверная маршрутизация**. Это значит, что весь ваш трафик всё равно сначала летит на ваш сервер, а уже там 3x-ui решает, в какой VPN-контейнер его отправить.

Если вы хотите сэкономить трафик сервера и снизить задержку для локальных (российских) сайтов, чтобы они вообще **не уходили в прокси**, маршрутизацию нужно настраивать на стороне клиента.

### Можно ли зашить это прямо в ссылку VLESS?
**Нет.** Стандартная ссылка `vless://...` содержит только ключи и адрес сервера. Она не умеет передавать правила маршрутизации.

### Как настроить обход прокси:
**1. Вручную в самом клиенте (Hiddify, v2rayN и т.д.):**
Большинство клиентов умеют делать это "из коробки".
- **В Hiddify:** Перейдите в *Настройки* -> *Маршрутизация* -> *Пользовательские правила*. В разделе **Напрямую (Direct)** добавьте: `geosite:ru`, `geoip:ru`, `.ru`.
- **В v2rayN / Nekoray:** Откройте настройки маршрутизации и пропишите аналогичные правила для обхода (Direct).

**2. Через профили-подписки (Продвинутый вариант):**
Если вы раздаете доступ друзьям и не хотите заставлять их ковыряться в настройках, вместо `vless://` ссылки им нужно выдавать ссылку на **Подписку (Subscription URL)**.
Вы можете разместить готовый файл конфигурации (в формате Sing-box JSON или Clash YAML) на любом простом веб-сервере. В этом файле вы пропишете и данные для подключения к VLESS, и готовые правила маршрутизации (отправляя локальные сайты в `direct`). Когда пользователь вставит эту ссылку в клиент, всё настроится автоматически.
