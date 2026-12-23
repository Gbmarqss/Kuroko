"""python -m kuroko [serve|login|device|run|batch] ..."""
import sys


def main():
    from .config import terminal_utf8
    terminal_utf8()
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("serve", [])
    if cmd == "serve":
        from .app import main as m; m(args)
    elif cmd == "login":
        sys.argv = ["kuroko.login", *args]; from .login import main as m; m()
    elif cmd == "device":
        from . import device; device._diagnostico()
    elif cmd in ("run", "batch"):
        import importlib; sys.argv = [f"kuroko.{cmd}", *args]; importlib.import_module(f"kuroko.{cmd}").main()
    else:
        print("uso: python -m kuroko [serve|login|device|run|batch]"); sys.exit(2)


if __name__ == "__main__":
    main()
