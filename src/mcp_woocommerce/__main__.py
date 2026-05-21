"""Entry point for uvx / python -m mcp_woocommerce."""
from .server import mcp


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
