"""Inject a fault into the running BMS simulator, for the live fail-safe demo (localhost only).

    py -3 tools/sim/inject_fault.py drop          # the BMS drops off the network (for --drop-seconds of the simulator)
    py -3 tools/sim/inject_fault.py delay         # every reply arrives late: commands time out
    py -3 tools/sim/inject_fault.py malformed     # replies carry an invalid function code
    py -3 tools/sim/inject_fault.py reject        # the BMS refuses new schedules (NACK)
    py -3 tools/sim/inject_fault.py none          # clear the fault
Options: --port 5020 (the simulator's port).

It writes the simulator's FAULT register (17), a test hook that a real BMS does not have. What happens next is not
scripted: SuryaSetu's watchdog and the simulator's own supervisor watchdog react as they would to a real fault (see
docs/hackathon/WP7_DEVICES.md), and the Devices screen shows it.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from suryasetu.integrations import modbus_bms as MB  # noqa: E402

CODES = {v: k for k, v in MB.FAULTS.items() if v} | {"none": 0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("fault", choices=sorted(CODES))
    ap.add_argument("--port", type=int, default=5020)
    a = ap.parse_args(argv)
    from pymodbus.client import ModbusTcpClient
    c = ModbusTcpClient("127.0.0.1", port=a.port, timeout=2, retries=0)
    if not c.connect():
        print(f"no BMS simulator on 127.0.0.1:{a.port}")
        return 1
    try:
        r = c.write_registers(MB.REG["FAULT"], [CODES[a.fault]], device_id=1)
        if r.isError():
            print(f"the simulator refused the write: {r}")
            return 1
    finally:
        c.close()
    print(f"BMS simulator on port {a.port}: fault = {a.fault}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
