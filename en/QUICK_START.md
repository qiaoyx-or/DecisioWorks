# Quick Start

## Environment

Run every command from the release root, which contains `requirements.txt`, `web_cockpit/` and `DataSets/`. Use that same root when following documentation stored under `en/`.

- Linux x86_64 with Python 3.11 or 3.12. The Python version and platform must match the protected runtime components in the package. The Docker template uses Python 3.12.
- Run `python3 -m pip install -r requirements.txt`.

## License

For a first license request, start the Web Cockpit as shown in the next section. Its pages and license-request function are available before a license is issued; planning and scheduling solves require a valid license.

Collect the hardware fingerprint on the machine intended for deployment and download the request JSON. Send it to the authorized license issuer; the filename is not fixed. Place the returned `license.rkey` in the release root, restart the Web service and check the license status. For Docker, use the container-based collection procedure below.

## Start

```bash
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/`. For a first run, check the license status, standardized data-interface validation, capability demo, and execution results in that order.

## Docker

These commands use a Linux shell and require Docker Engine and the Docker Compose plugin. Check availability with `docker compose version`. The container uses Python 3.12; building the image installs the release dependencies.

**1. Prepare the image and fixed runtime identifiers.** Build from a complete release. Keep license files and customer data outside the build directory and supply them through read-only mounts. The MAC below is an example: use a distinct value for each deployment on the same network and keep the selected value after requesting a license.

If your local installation already contains a license or customer data, build from a separate clean copy of the release.

```bash
export DECISIOWORKS_CONTAINER_MAC=02:42:ac:14:00:14
docker build -f Dockerfile.commercial -t decisioworks-commercial:latest .
mkdir -p ../decisioworks-license
```

**2. Generate the first request in a one-shot container.** This step needs no existing license file and does not start the Web service. It uses the same image, hostname and MAC as the deployed service and writes the JSON to the host.

```bash
docker run --rm --pull never \
  --hostname decisioworks-commercial \
  --mac-address "$DECISIOWORKS_CONTAINER_MAC" \
  decisioworks-commercial:latest \
  python3 -c "import json; from web_cockpit.license_request import build_license_request; print(json.dumps(build_license_request(), ensure_ascii=False, indent=2))" \
  > ../decisioworks-license/request.json
python3 -m json.tool ../decisioworks-license/request.json > /dev/null
```

After the commands succeed, send `request.json` to the issuer. The default request is for a professional license lasting 365 days; the issued license determines the actual permissions and duration. Include any different licensing requirements with the request. Skip collection if you already hold a matching license.

**3. Mount the issued license and start the service.** Place it at `../decisioworks-license/license.rkey`, or set the variable below to its actual absolute path. The file must exist and be readable by the container user (UID `10001`).

```bash
export DECISIOWORKS_LICENSE_FILE="$(realpath ../decisioworks-license/license.rkey)"
docker compose -f docker-compose.commercial.yml up -d --no-build --pull never
```

Open `http://127.0.0.1:8765/`, check the license status and run an included scenario. `--no-build --pull never` uses the local image prepared for the request without rebuilding or pulling an image; see the [Docker Compose command reference](https://docs.docker.com/reference/cli/docker/compose/up/).

By default, `customer_data/` is mounted read-only at `/app/customer_data`; set `DECISIOWORKS_DATA_DIR` to use a path outside the build directory. When using the default location, add customer data after building the image. Keep the same host, image, hostname and MAC for later starts; collect a new request when the environment or runtime identifiers change. You can retain deployment variables in an existing `.env` file or startup script; see [Compose environment variables](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/).
