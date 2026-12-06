"""Read the car's odometer from Polestar and write it into data.js.

Run by .github/workflows/update-mileage.yml. Needs POLESTAR_USERNAME and
POLESTAR_PASSWORD (repository secrets); POLESTAR_VIN is optional and only
needed if the account has more than one car.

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

DATA_FILE = Path(__file__).resolve().parent.parent / "data.js"
PREFIX = "window.LEASE_DATA = "
LOCAL_TZ = ZoneInfo("America/New_York")
METERS_PER_MILE = 1609.344

log = logging.getLogger("update_mileage")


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
        return {
            "odometer_miles": round(odo.odometer_meters / METERS_PER_MILE, 1),
            "taken": taken.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
            "source": "polestar",
        }
    finally:
        try:
            await api.async_logout()
        except Exception:
            pass
        await api.client_session.aclose()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    data = load()
    data["last_run"] = local_now()

    try:
        reading = asyncio.run(read_odometer())
    except Exception as exc:
        log.error("Update failed: %s: %s", type(exc).__name__, exc)
        # Keep the page's wording generic; details are in the workflow log.
        data["last_error"] = "the automatic update failed"
        save(data)
        return 2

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
