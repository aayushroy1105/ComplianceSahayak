"""Request Uvicorn shutdown even if native Paddle owns process signal handlers."""
import asyncio
from pathlib import Path
import sys

from uvicorn import Config, Server


async def main(port, stop_file):
    server = Server(Config("ocr_api.server:app", host="127.0.0.1", port=port, proxy_headers=False,
                           access_log=False, timeout_graceful_shutdown=20))
    task = asyncio.create_task(server.serve())
    while not task.done():
        if stop_file.exists():
            server.should_exit = True
        await asyncio.sleep(0.2)
    await task
    if not server.started:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), Path(sys.argv[2])))
