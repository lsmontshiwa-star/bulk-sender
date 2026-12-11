"""Bulk Sender runner.

  python -m bulksender tick            one run (what the sheet's timer triggers)
  python -m bulksender loop --every 10 keep running on this computer, one run every 10 minutes
  python -m bulksender test            log into every inbox and send each a test email to itself
"""
import argparse
import sys
import time
import traceback

from .sheet import Sheet
from .tick import run


def main(argv=None):
    p = argparse.ArgumentParser(prog='bulksender')
    p.add_argument('mode', choices=['tick', 'loop', 'test'], nargs='?', default='tick')
    p.add_argument('--every', type=int, default=10, help='minutes between runs in loop mode')
    a = p.parse_args(argv)
    sheet = Sheet()
    if a.mode == 'loop':
        while True:
            try:
                run(sheet, 'tick')
            except SystemExit as e:
                print('Stopped this run:', e, flush=True)
            except Exception:
                traceback.print_exc()
            time.sleep(max(1, a.every) * 60)
    run(sheet, a.mode)


if __name__ == '__main__':
    sys.exit(main())
