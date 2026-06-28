# Настройка MikroTik для работы со Smart-Proxy (VLESS/Reality)

Поскольку протоколы Xray (VLESS, VMess, Trojan, Reality) являются слишком сложными для стандартных ядер маршрутизаторов, **MikroTik (RouterOS) не поддерживает их "из коробки"**. 

Однако, начиная с **RouterOS версии 7**, в MikroTik появилась официальная поддержка **Контейнеров (Docker)**. С помощью этой функции мы можем запустить легковесный клиент Xray прямо внутри самого роутера и заворачивать в него трафик нашей домашней или офисной сети!

---

## 📋 Требования
1. Роутер на базе **RouterOS 7.4** или новее.
2. Архитектура процессора: **ARM, ARM64** или **x86/x86_64** (архитектуры MIPS/MIPSBE и TILE контейнеры *не поддерживают*).
3. Пакет **container** должен быть установлен (скачивается с официального сайта MikroTik в разделе Extra packages).
4. Желательно иметь **USB-флешку**, так как контейнеры могут изнашивать встроенную NAND-память роутера (хотя для простого Xray клиента износ минимален).

---

## Шаг 1: Включение поддержки контейнеров

По соображениям безопасности функция контейнеров отключена по умолчанию. Чтобы её включить:

1. Откройте терминал (New Terminal) в WinBox и введите команду:
   ```routeros
   /system/device-mode/update container=yes
   ```
2. Роутер попросит физически подтвердить действие: **нажмите кнопку Reset на самом роутере** (или выключите/включите питание из розетки в течение 5 минут).
3. Убедитесь, что пакет установлен: в разделе `System -> Packages` должен быть активен пакет `container`.

---

## Шаг 2: Настройка сети для контейнера (VETH)

Контейнеру нужен свой виртуальный сетевой интерфейс (VETH) и IP-адрес, чтобы роутер мог общаться с ним.

В терминале WinBox:
```routeros
# 1. Создаем виртуальный интерфейс (например, с IP 172.17.0.2)
/interface/veth/add name=veth-xray address=172.17.0.2/24 gateway=172.17.0.1

# 2. Создаем Bridge для контейнеров и даем ему IP шлюза (172.17.0.1)
/interface/bridge/add name=bridge-docker
/ip/address/add address=172.17.0.1/24 interface=bridge-docker

# 3. Добавляем виртуальный интерфейс в Bridge
/interface/bridge/port/add bridge=bridge-docker interface=veth-xray

# 4. Включаем NAT для сети контейнеров (чтобы контейнер имел выход в интернет)
/ip/firewall/nat/add chain=srcnat action=masquerade src-address=172.17.0.0/24
```

---

## Шаг 3: Подготовка конфигурации Xray (config.json)

Теперь нам нужен конфигурационный файл клиента Xray, который будет подключаться к нашей панели 3X-UI и поднимать локальный SOCKS5 или HTTP прокси.

1. Откройте панель **3X-UI**.
2. В разделе "Клиенты" найдите своего клиента и скопируйте его конфигурацию (кнопка копирования JSON, либо экспорт в клиент v2rayN и выгрузка `config.json`).
3. Конфигурацию нужно немного модифицировать. В блоке `inbounds` нужно указать локальный прокси, например HTTP, порт 10809 и SOCKS порт 10808:

**Пример `config.json`:**
```json
{
  "inbounds": [
    {
      "port": 10808,
      "listen": "0.0.0.0",
      "protocol": "socks",
      "settings": {
        "udp": true
      }
    },
    {
      "port": 10809,
      "listen": "0.0.0.0",
      "protocol": "http"
    }
  ],
  "outbounds": [
    {
      "protocol": "vless",
      "settings": {
        "vnext": [
          {
            "address": "vpn-client.gegaremant.ru",
            "port": 443,
            "users": [
              {
                "id": "ВАШ-UUID-ИЗ-ПАНЕЛИ",
                "encryption": "none",
                "flow": ""
              }
            ]
          }
        ]
      },
      "streamSettings": {
        "network": "ws",
        "security": "tls",
        "tlsSettings": {
          "serverName": "vpn-client.gegaremant.ru"
        },
        "wsSettings": {
          "path": "/smart-vless/",
          "headers": {
            "Host": "vpn-client.gegaremant.ru"
          }
        }
      }
    }
  ]
}
```
*Замените блок `outbounds` на свои актуальные данные из панели.*

4. В WinBox перейдите в **Files**. 
5. Создайте папку `xray` (или `disk1/xray`, если используете флешку).
6. Загрузите ваш готовый файл `config.json` в эту папку.

---

## Шаг 4: Загрузка и запуск Docker контейнера

1. Настроим Registry (источник образов), чтобы роутер скачивал их с Docker Hub:
   ```routeros
   /container/config/set registry-url=https://registry-1.docker.io tmpdir=disk1/pull
   ```
   *(Замените `disk1` на имя вашей флешки, либо просто удалите `tmpdir`, если памяти роутера достаточно).*

2. Скачиваем и создаем контейнер `teddysun/xray` (официальный и легкий образ):
   ```routeros
   /container/add remote-image=teddysun/xray:latest interface=veth-xray root-dir=disk1/xray-root mounts=xray-config
   ```

3. Нужно добавить точку монтирования (Mounts), чтобы пробросить наш файл `config.json` внутрь контейнера:
   ```routeros
   /container/mounts/add name=xray-config src=disk1/xray/config.json dst=/etc/xray/config.json
   ```

4. Запускаем контейнер! В разделе **Container** выберите созданный контейнер и нажмите **Start**. Его статус должен смениться на `running`.

---

## Шаг 5: Маршрутизация трафика в прокси (Списки или Mangle)

Теперь у вас внутри роутера работает Xray-клиент, который слушает HTTP-прокси на `172.17.0.2:10809` и SOCKS5 на `172.17.0.2:10808`.

Так как MikroTik не умеет прозрачно отправлять TCP-трафик сразу в SOCKS-порт без сложных манипуляций (RedSocks/TPROXY), самый простой и надежный метод — **использовать этот IP в качестве прокси на устройствах**, либо использовать маршрутизацию L7.

### Метод А: Прозрачная маршрутизация (через Dokodemo-door)
Если вы хотите прозрачно заворачивать трафик, нужно в конфигурации Xray (`config.json`) вместо SOCKS настроить Inbound типа `dokodemo-door`:

```json
{
  "port": 12345,
  "listen": "0.0.0.0",
  "protocol": "dokodemo-door",
  "settings": {
    "network": "tcp,udp",
    "followRedirect": true
  },
  "sniffing": {
    "enabled": true,
    "destOverride": ["http", "tls"]
  }
}
```

А в самом MikroTik настроить проброс нужного трафика (DST-NAT) на порт `12345` контейнера:

```routeros
# Создаем список IP, которые хотим пускать через VPN
/ip/firewall/address-list/add list=VPN_DOMAINS address=instagram.com
/ip/firewall/address-list/add list=VPN_DOMAINS address=2ip.io

# Заворачиваем трафик на эти адреса в контейнер Xray
/ip/firewall/nat/add chain=dstnat action=dst-nat to-addresses=172.17.0.2 to-ports=12345 dst-address-list=VPN_DOMAINS protocol=tcp
```

### Метод Б: Указать SOCKS5 прямо в браузере или Telegram
Вы можете настроить Telegram или браузер (через расширения вроде FoxyProxy или Proxy SwitchyOmega) на вашем компьютере:
- **Тип:** SOCKS5
- **Хост:** `172.17.0.2` *(IP контейнера, роутер его пробросит)*
- **Порт:** `10808`

### Метод В: Интеграция с PAC файлами (Для опытных)
Вы можете положить PAC-файл на роутер (Web Proxy) или настроить WPAD, чтобы клиенты локальной сети автоматически получали настройки прокси `172.17.0.2:10809` для нужных сайтов.

---

## ✅ Проверка работоспособности
1. Убедитесь, что контейнер работает: `/container/print`
2. Откройте логи контейнера, чтобы убедиться, что Xray подключился к серверу: `/container/print` (нажмите на контейнер и посмотрите Log).
3. Попробуйте обратиться к `http://172.17.0.2:10809` с вашего компьютера. Если соединение устанавливается — прокси работает и готов к использованию!
