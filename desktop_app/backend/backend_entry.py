import os
import sys

# Make sure both this folder and wosb_cli root are importable when frozen by PyInstaller
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # wosb_cli
for p in (HERE, ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from server import main

if __name__ == '__main__':
    main()
