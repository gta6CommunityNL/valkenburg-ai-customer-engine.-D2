"""Minimal HTTPS CONNECT egress proxy with DNS validation and IP pinning.

Only CONNECT host:443 is accepted. DNS is resolved once per tunnel; every
returned address must be globally routable, and the TCP socket connects to a
validated numeric IP. TLS/SNI validation remains at the HTTP client.
"""
import asyncio
import ipaddress
import re
import socket

MAX_HEADER = 8192
CONNECT_TIMEOUT = 10
IDLE_TIMEOUT = 60

def validate_host_port(authority: str) -> tuple[str, int]:
    if not authority or "@" in authority or "/" in authority or "\\" in authority:
        raise ValueError("invalid CONNECT authority")
    host, sep, port_text = authority.rpartition(":")
    if not sep or not port_text.isdigit() or int(port_text) != 443:
        raise ValueError("only port 443 is permitted")
    host = host.rstrip(".").lower()
    if not host or host.startswith("[") or ":" in host:
        raise ValueError("IP literals are not permitted")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP literals are not permitted")
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError("invalid hostname") from exc
    labels = ascii_host.split(".")
    if len(ascii_host) > 253 or len(labels) < 2 or any(
        not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in labels
    ):
        raise ValueError("invalid hostname")
    host = ascii_host
    if host in {"localhost"} or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid")):
        raise ValueError("local hostname is not permitted")
    return host, 443

def validate_resolved_addresses(records) -> list[str]:
    addresses = []
    for record in records:
        raw = record[4][0]
        ip = ipaddress.ip_address(raw.split("%", 1)[0])
        if not ip.is_global:
            raise ValueError("DNS resolved to a non-public IP address")
        addresses.append(str(ip))
    if not addresses:
        raise ValueError("hostname has no address records")
    return list(dict.fromkeys(addresses))

async def resolve_public(host: str) -> list[str]:
    loop = asyncio.get_running_loop()
    records = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return validate_resolved_addresses(records)

async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        while True:
            data = await asyncio.wait_for(reader.read(65536), timeout=IDLE_TIMEOUT)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except (asyncio.TimeoutError, ConnectionError, OSError):
        pass
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except OSError:
            pass

async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    upstream_writer = None
    try:
        header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=CONNECT_TIMEOUT)
        if len(header) > MAX_HEADER:
            raise ValueError("header too large")
        lines = header.decode("ascii", "strict").split("\r\n")
        parts = lines[0].split()
        if len(parts) != 3 or parts[0].upper() != "CONNECT" or parts[2] not in ("HTTP/1.0", "HTTP/1.1"):
            raise ValueError("CONNECT required")
        host, port = validate_host_port(parts[1])
        # Resolve once, reject the entire answer set if any address is non-public.
        addresses = await resolve_public(host)
        last_error = None
        upstream_reader = None
        for address in addresses:
            try:
                upstream_reader, upstream_writer = await asyncio.wait_for(
                    asyncio.open_connection(address, port), timeout=CONNECT_TIMEOUT
                )
                break
            except OSError as exc:
                last_error = exc
        if upstream_writer is None:
            raise OSError("no validated address could be reached") from last_error
        writer.write(b"HTTP/1.1 200 Connection Established\r\nProxy-Agent: VV-Egress\r\n\r\n")
        await writer.drain()
        await asyncio.gather(pipe(reader, upstream_writer), pipe(upstream_reader, writer))
    except Exception:
        try:
            writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
        except OSError:
            pass
    finally:
        if upstream_writer and not upstream_writer.is_closing():
            upstream_writer.close()
            try:
                await upstream_writer.wait_closed()
            except OSError:
                pass
        if not writer.is_closing():
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

async def main():
    server = await asyncio.start_server(handle, "0.0.0.0", 3128, limit=MAX_HEADER + 1)
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())
