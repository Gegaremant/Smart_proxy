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

