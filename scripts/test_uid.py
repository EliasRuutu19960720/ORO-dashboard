import asyncio
from app.chain_lookup import lookup_hotkey

async def main():
    hk = "5EF9gD3SXHCwpd2bx3SFYQbDL9piEQFRUEu4jniXJm7VUYLU"
    print(await lookup_hotkey(hk))

asyncio.run(main())
