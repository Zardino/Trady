#!/usr/bin/env python3
from full_data_utils import batch_name, common_parser, download_market_context, ensure_dirs

if __name__ == "__main__":
    args = common_parser().parse_args()
    ensure_dirs()
    download_market_context(args.start_date, args.force, args.dry_run, batch_name(args.max_tickers, args.batch_size))
