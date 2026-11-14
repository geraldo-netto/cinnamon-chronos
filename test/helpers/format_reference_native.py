"""T1181: native availability follows the process locale, not English assumptions."""

import json
import locale
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "files/chronos@geraldo-netto"))
from chronos_format_native import NativeFormatRenderer
from chronos_format_reference import reference_rows


def main():
    locale.setlocale(locale.LC_ALL, "")
    renderer = NativeFormatRenderer()
    try:
        rows = reference_rows(renderer.render)
        print(json.dumps({row.token: {"available": row.available, "example": row.example}
                          for row in rows}))
    finally:
        renderer.close()


if __name__ == "__main__":
    main()
