#!/usr/bin/env python3
from full_data_utils import ensure_dirs, final_health_check

if __name__ == "__main__":
    ensure_dirs()
    raise SystemExit(1 if final_health_check() == "FAILED" else 0)
