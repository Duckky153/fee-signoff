#!/bin/sh
# The page on this computer, on the first free port from 5100 to 5199.
cd "$(dirname "$0")/site" && python3 -c "
import http.server, socketserver
for port in range(5100, 5200):
    try:
        s = socketserver.TCPServer(('127.0.0.1', port), http.server.SimpleHTTPRequestHandler); break
    except OSError:
        continue
print('The page: http://127.0.0.1:%d/' % port); s.serve_forever()"
