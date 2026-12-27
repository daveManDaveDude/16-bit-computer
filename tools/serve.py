"""Serve only the development workbench on loopback. No file browsing."""
from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .fpga import ROOT, BUILD

FILES = {"/"+name: ROOT/"web"/name for name in (
    "index.html","style.css","panels.css","studio.css","machine.js","raster.js","rewind.js","effects.js","drive.js","probes.js",
    "timing.js","logic.js","studio.js","app.js")}
FILES["/"]=FILES["/index.html"]
FILES["/build/cartridge.js"]=BUILD/"cartridge.js"
FILES["/Genesis.html"]=BUILD/"Genesis.html"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        resource=FILES.get(self.path.split("?")[0])
        if not resource or not resource.is_file():
            self.send_error(404)
            return
        body=resource.read_bytes()
        self.send_response(200)
        mime={".html":"text/html",".js":"text/javascript",".css":"text/css"}[resource.suffix]
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=7616)
    args=parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1",args.port),Handler) as app:
        print(f"Genesis development preview http://127.0.0.1:{args.port}",flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
