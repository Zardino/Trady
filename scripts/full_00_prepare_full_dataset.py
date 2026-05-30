#!/usr/bin/env python3
from full_data_utils import FULL_ROOT, ensure_dirs, log_event

if __name__ == "__main__":
    ensure_dirs()
    log_event(f"FULL_DATASET structure ready at {FULL_ROOT}")
