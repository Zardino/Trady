#!/usr/bin/env python3
from full_data_utils import build_combined_dataset, common_parser, ensure_dirs

if __name__ == "__main__":
    args = common_parser().parse_args()
    ensure_dirs()
    build_combined_dataset(args.max_tickers)
