# FUSIÓN HOME
Prototype with demonstration data. No real devices are connected and there is no login yet:
keep it on your home network and do not publish it through the reverse proxy.

## Deploy on the Raspberry Pi
    docker compose up -d --build
Open http://<pi-address>:8090 (fonts and icons need internet access).

## Stop only this app
    docker compose down
