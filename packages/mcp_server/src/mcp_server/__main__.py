"""Entry point: `python -m mcp_server`."""

from mcp_server.tools import mcp


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
