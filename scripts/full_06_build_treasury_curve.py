#!/usr/bin/env python3
from full_data_utils import batch_name, build_treasury_curve, common_parser, ensure_dirs

if __name__ == "__main__":
    args = common_parser().parse_args()
    ensure_dirs()
    build_treasury_curve(args.start_date, args.dry_run, batch_name(args.max_tickers, args.batch_size))
