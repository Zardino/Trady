#!/usr/bin/env python3
from full_data_utils import build_breadth, common_parser, ensure_dirs

if __name__ == "__main__":
    args = common_parser().parse_args()
    ensure_dirs()
    build_breadth(args.start_date, args.max_tickers, args.dry_run, args.batch_size)
