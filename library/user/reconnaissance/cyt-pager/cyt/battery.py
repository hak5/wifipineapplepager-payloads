"""The Pager's battery, as the kernel reports it: only read."""
import glob

ROOT = "/sys/class/power_supply"


def read(root=ROOT):
    """{percent, status, voltage in V, temperature in degrees C, health}, None for what is
    not known; None without a battery."""
    for path in sorted(glob.glob(f"{root}/*/uevent")):
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().splitlines()
        except OSError:
            continue
        values = dict(line.split("=", 1) for line in lines if "=" in line)

        def number(name, unit=1):
            try:
                return int(values[f"POWER_SUPPLY_{name}"]) / unit
            except (KeyError, ValueError):
                return None
        if values.get("POWER_SUPPLY_TYPE") != "Battery" or number("PRESENT") == 0:
            continue
        percent = number("CAPACITY")
        return {"percent": None if percent is None else int(percent),
                "status": values.get("POWER_SUPPLY_STATUS") or None,
                "voltage": number("VOLTAGE_NOW", 1_000_000), "temperature": number("TEMP", 10),
                "health": values.get("POWER_SUPPLY_HEALTH") or None}
    return None
