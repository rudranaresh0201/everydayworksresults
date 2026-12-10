#!/usr/bin/python3
"""Local test server for the browser-download action (127.0.0.1 only).
/            a page with one link and a sentence to copy
/report.pdf  a small generated PDF, sent as an attachment so Chrome downloads it without asking"""
import http.server, sys
PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n") + b"%" + b"x" * 20000 + b"\n"
PAGE = b"""<!doctype html><title>Download test</title><a href="/report.pdf">Download the report</a>
<p>The quick brown fox jumps over the lazy dog.</p>"""
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/report.pdf"):
            self.send_response(200); self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", 'attachment; filename="report.pdf"'); self.send_header("Content-Length", str(len(PDF)))
            self.end_headers(); self.wfile.write(PDF)
        else:
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(PAGE)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
