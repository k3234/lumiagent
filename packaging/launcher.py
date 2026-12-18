"""LumiAgent launcher: starts the bundled local server; side models.json overrides bundled defaults."""

import os
import pathlib
import shutil
import sys


def main():
    base = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(__file__).resolve().parent))
    side = pathlib.Path(sys.executable).resolve().parent / "models.json"
    if side.exists():
        shutil.copy2(side, base / "models.json")

    import yuanheng.server as server

    server.PORT = int(os.environ.get("YUANHENG_PORT", "8765"))
    httpd = server.build_server()
    print(f"LumiAgent {server.__version__} listening on http://127.0.0.1:{server.PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
