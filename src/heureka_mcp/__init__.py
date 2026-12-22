from .server import mcp


def main() -> None:
    # To print the banner, FastMCP also checks PyPI for a newer release of itself.
    mcp.run(show_banner=False)
