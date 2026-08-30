# Quick Start

## Environment

- Linux x86_64 with Python 3.11 or 3.12. The Python version and platform must match the protected runtime components in the package. The Docker template uses Python 3.12.
- Run `python3 -m pip install -r requirements.txt`.

## License

Use the license-request function in the Web Cockpit to collect the hardware fingerprint and create a request JSON file. The filename is not fixed. Send the request JSON to the authorized license issuer, then place the returned `license.rkey` in the release root.

## Start

```bash
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/`. For a first run, check the license status, standardized data-interface validation, capability demo, and execution results in that order.

## Docker

Docker licenses are bound to container runtime identifiers. The release template fixes the container hostname and uses `DECISIOWORKS_CONTAINER_MAC` as a stable, configurable MAC address. Set this value, start the container, and collect the license request from that same container. Do not change it after the license has been issued. A migrated container or changed runtime identity requires a new license request.

```bash
DECISIOWORKS_CONTAINER_MAC=02:42:ac:14:00:14 DECISIOWORKS_LICENSE_FILE=/absolute/path/license.rkey docker compose -f docker-compose.commercial.yml up --build
```

Customer data can be placed in `customer_data/`, which is mounted read-only at `/app/customer_data` inside the container.
