#!/usr/bin/env python3
from full_data_utils import common_parser, ensure_dirs, validate_raw_data

if __name__ == "__main__":
    args = common_parser().parse_args()
    ensure_dirs()
    validate_raw_data(args.max_tickers)
