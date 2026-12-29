import asyncio, websockets
async def ask(origin):
    try:
        async with websockets.connect("ws://127.0.0.1:8860/terminal/claude?rows=20&cols=80", origin=origin) as s: await s.recv(); return "LET IN"
    except Exception as error: return f"refused ({str(error)[:60]})"
for origin in ("https://evil.example", "http://127.0.0.1:9999", None): print(origin, "->", asyncio.run(ask(origin)))
