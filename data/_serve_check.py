# data/_serve_check.py  起一个真实 HTTP 服务验证（用完自动关闭）
import sys
import threading

import requests
from werkzeug.serving import make_server

sys.path.insert(0, r"C:\Users\18882\Desktop\考研project")
from app import app

PORT = 5057
srv = make_server("127.0.0.1", PORT, app)
thread = threading.Thread(target=srv.serve_forever)
thread.start()

base = "http://127.0.0.1:%d" % PORT
checks = ["/", "/schools?school_type=985", "/scorelines?category=工学&zone=A",
          "/static/css/style.css"]

try:
    for path in checks:
        r = requests.get(base + path, timeout=10)
        ctype = r.headers.get("Content-Type", "")
        print("%-40s status=%s len=%s type=%s" % (path, r.status_code, len(r.text), ctype))
finally:
    srv.shutdown()
    thread.join()
    print("server closed")
