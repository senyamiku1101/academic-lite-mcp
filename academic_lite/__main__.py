"""Shared console-script and python -m entry point."""
import argparse
import asyncio

from . import __version__


async def serve() -> None:
    from mcp.server.stdio import stdio_server

    from .server import server

    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="academic-lite-mcp",
        description="Run the Academic Lite MCP server over stdio.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args()
    asyncio.run(serve())


if __name__ == "__main__":
    main()
