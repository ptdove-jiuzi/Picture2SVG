# -*- coding: utf-8 -*-
"""Picture2SVG launcher.

Usage:  python run.py            (GUI)
        python run.py --worker   (inference subprocess, used by the packaged exe)
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from picture2svg.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
