"""Comprueba si el motor responde en http://127.0.0.1:8000."""
from __future__ import annotations

import traceback
import urllib.error
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent / "arranque_status.txt"
BASE = "http://127.0.0.1:8000"


def _get(path: str, timeout: float = 8.0) -> tuple[int, str]:
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        body = r.read(800).decode("utf-8", errors="replace")
        return r.status, body


def main() -> int:
    lineas: list[str] = []
    try:
        status, body = _get("/")
        lineas.append(f"OK_ROOT {status}")
        if "<html" in body.lower() or "login" in body.lower() or "<!doctype" in body.lower():
            lineas.append("HTML_LOGIN_OK")
        else:
            lineas.append(f"HTML_SNIPPET {body[:120].replace(chr(10), ' ')}")
    except Exception:
        OUT.write_text("FAIL_ROOT\n" + traceback.format_exc(), encoding="utf-8")
        print(OUT.read_text(encoding="utf-8"))
        return 1

    try:
        status, body = _get("/api/estado", timeout=5.0)
        lineas.append(f"OK_ESTADO {status}")
        lineas.append(body[:200].replace("\n", " "))
    except urllib.error.HTTPError as e:
        lineas.append(f"ESTADO_HTTP {e.code}")
    except Exception as ex:
        lineas.append(f"ESTADO_FAIL {ex}")

    texto = "\n".join(lineas) + "\n"
    OUT.write_text(texto, encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
