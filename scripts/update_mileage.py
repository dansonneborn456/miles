"""Read the car's odometer from Polestar and write it into data.js.

Run by .github/workflows/update-mileage.yml. Needs POLESTAR_USERNAME and
POLESTAR_PASSWORD (repository secrets); POLESTAR_VIN is optional and only
needed if the account has more than one car.

Lease settings come from config.json and are copied into data.js on every
run. The car's model name and year come from the Polestar account. Set
RESET_HISTORY=true to drop the old readings and start fresh (for a new car).

On failure the script still writes data.js (last_run and last_error) so the
page can say the update failed, then exits with status 2 so the workflow run
is marked failed after the file is committed.
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data.js"
CONFIG_FILE = ROOT / "config.json"
CONFIG_KEYS = ("lease_start", "lease_end", "allowance_miles", "start_odometer_miles")
PREFIX = "window.LEASE_DATA = "
LOCAL_TZ = ZoneInfo("America/New_York")
METERS_PER_MILE = 1609.344

log = logging.getLogger("update_mileage")


def load_config() -> dict:
    cfg = json.loads(CONFIG_FILE.read_text())
    missing = [k for k in CONFIG_KEYS[:3] if k not in cfg]
    if missing:
        raise SystemExit(f"config.json is missing: {', '.join(missing)}")
    for k in ("lease_start", "lease_end"):
        datetime.strptime(cfg[k], "%Y-%m-%d")  # fails loudly on a bad date
    return {
        "lease_start": cfg["lease_start"],
        "lease_end": cfg["lease_end"],
        "allowance_miles": cfg["allowance_miles"],
        "start_odometer_miles": cfg.get("start_odometer_miles", 0),
    }


def load() -> dict:
    text = DATA_FILE.read_text().strip()
    if not text.startswith(PREFIX):
        raise SystemExit(f"{DATA_FILE} does not start with {PREFIX!r}")
    return json.loads(text[len(PREFIX):].rstrip(";"))


def save(data: dict) -> None:
    # CRLF to match the file's existing line endings (keeps diffs small).
    with open(DATA_FILE, "w", newline="\r\n") as fp:
        fp.write(PREFIX + json.dumps(data, indent=1) + ";\n")


def local_now() -> str:
    return datetime.now(LOCAL_TZ).replace(microsecond=0).isoformat()


async def read_odometer() -> dict:
    from pypolestar import PolestarApi

    username = os.environ.get("POLESTAR_USERNAME")
    password = os.environ.get("POLESTAR_PASSWORD")
    if not username or not password:
        raise RuntimeError("POLESTAR_USERNAME / POLESTAR_PASSWORD secrets are not set")
    wanted_vin = os.environ.get("POLESTAR_VIN") or None

    api = PolestarApi(
        username=username,
        password=password,
        vins=[wanted_vin] if wanted_vin else None,
        enable_grpc=False,
    )
    try:
        await api.async_init()
        vins = api.get_available_vins()
        if not vins:
            raise RuntimeError("no car found on this Polestar account")
        if len(vins) > 1 and not wanted_vin:
            raise RuntimeError(f"{len(vins)} cars on this account; set the POLESTAR_VIN secret")
        vin = vins[0]

        await api.update_latest_data(vin, update_telematics=True, update_grpc=False)
        telematics = api.get_car_telematics(vin)
        odo = telematics.odometer if telematics else None
        if odo is None or odo.odometer_meters is None:
            raise RuntimeError("Polestar returned no odometer reading")

        taken = odo.event_updated_timestamp or datetime.now(timezone.utc)
        if taken.tzinfo is None:
            taken = taken.replace(tzinfo=timezone.utc)
        info = api.get_car_information(vin)
        reading = {
            "odometer_miles": round(odo.odometer_meters / METERS_PER_MILE, 1),
            "taken": taken.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
            "source": "polestar",
        }
        car = {
            "model": info.model_name if info else None,
            "model_year": info.model_year if info else None,
        }
        return reading, car
    finally:
        try:
            await api.async_logout()
        except Exception:
            pass
        await api.client_session.aclose()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    data = load()
    data["config"] = load_config()
    data["last_run"] = local_now()

    try:
        reading, car = asyncio.run(read_odometer())
    except Exception as exc:
        log.error("Update failed: %s: %s", type(exc).__name__, exc)
        # Keep the page's wording generic; details are in the workflow log.
        data["last_error"] = "the automatic update failed"
        save(data)
        return 2

    if os.environ.get("RESET_HISTORY", "").lower() == "true":
        log.info("Starting history fresh")
        data["history"] = []
    car_data = data.setdefault("car", {})
    for key, value in car.items():
        if value:
            car_data[key] = value

    history = data.setdefault("history", [])
    if not history or history[-1].get("taken") != reading["taken"]:
        history.append(reading)
    data["latest"] = reading
    data["last_success"] = data["last_run"]
    data["last_error"] = None
    save(data)
    log.info("Odometer %.1f mi (reported %s)", reading["odometer_miles"], reading["taken"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
