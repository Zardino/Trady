#!/usr/bin/env python3
from full_data_utils import common_parser, fetch_universe

if __name__ == "__main__":
    args = common_parser().parse_args()
    fetch_universe(args.dry_run)
