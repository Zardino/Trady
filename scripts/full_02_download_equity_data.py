#!/usr/bin/env python3
from full_data_utils import common_parser, download_equity_data, ensure_dirs

if __name__ == "__main__":
    args = common_parser().parse_args()
    ensure_dirs()
    download_equity_data(args.start_date, args.max_tickers, args.force, args.dry_run, args.batch_size)
