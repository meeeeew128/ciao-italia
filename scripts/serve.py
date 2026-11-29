import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

parser = argparse.ArgumentParser(description="Serve the CIAO, ITALIA. static site")
parser.add_argument("--host", default="0.0.0.0")
parser.add_argument("--port", default=3000, type=int)
parser.add_argument("--strictPort", action="store_true")
args = parser.parse_args()
public = Path(__file__).resolve().parents[1] / "public"
handler = partial(SimpleHTTPRequestHandler, directory=str(public))
with ThreadingHTTPServer((args.host, args.port), handler) as server:
    server.serve_forever()
