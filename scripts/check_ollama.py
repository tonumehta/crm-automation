#!/usr/bin/env python3
"""Verify DGX Ollama connectivity from this machine."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.ollama_client import check_ollama_health


async def main() -> None:
    result = await check_ollama_health()
    if result.get("ok"):
        print("OK — Ollama reachable at", result["url"])
        print("Models:", ", ".join(result.get("models", [])))
    else:
        print("FAIL —", result.get("error"))
        print("URL:", result.get("url"))
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
