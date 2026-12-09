"""Start ParkFlow on Windows with the standard Python launcher or run.ps1."""
import argparse
import json
import os
import socket
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError,HTTPError
from parkflow.runtime import service_id
from urllib.request import build_opener, ProxyHandler

ROOT=Path(__file__).resolve().parent
PORT=8766
API=f"http://127.0.0.1:{PORT}"
opener=build_opener(ProxyHandler({}))

def probe(port,expected):
    # Windows may take longer to reject a loopback connection than our HTTP
    # timeout. Check whether a listener can actually claim the address first.
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as candidate:
            if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
                candidate.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            candidate.bind(("127.0.0.1",port))
        return "free"
    except OSError:
        pass
    try:
        with opener.open(f"http://127.0.0.1:{port}/health",timeout=1) as response:
            info=json.load(response)
    except HTTPError:return "occupied"
    except URLError:return "occupied"
    except (ValueError,OSError):return "occupied"
    if not isinstance(info,dict):return "occupied"
    return "ready" if info.get("service")=="ParkFlow" and info.get("installation")==expected and info.get("ok") else "occupied"

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--kiosk",action="store_true");args=parser.parse_args()
    if sys.version_info<(3,10):raise RuntimeError("Cần Python 3.10 trở lên.")
    interpreter=ROOT/".venv"/"Scripts"/"python.exe"
    if not interpreter.is_file():
        print("Đang tạo môi trường Python cho ParkFlow…",flush=True)
        subprocess.run([sys.executable,"-m","venv",str(ROOT/".venv")],check=True)
    check=subprocess.run([str(interpreter),"-c","import fastapi,uvicorn,jwt,qrcode,requests,cv2,tkinter;from PIL import ImageTk"],capture_output=True)
    if check.returncode:
        print("Đang cài các thư viện cần thiết…",flush=True)
        subprocess.run([str(interpreter),"-m","pip","install","--disable-pip-version-check","-r",str(ROOT/"requirements.txt")],check=True)
    expected=service_id()
    candidates=[(p,probe(p,expected)) for p in range(PORT,PORT+4)]
    ready=next((p for p,state in candidates if state=="ready"),None)
    port=ready or next((p for p,state in candidates if state=="free"),None)
    if port is None:raise RuntimeError("Các cổng 8766–8769 đều đang bận.")
    if not ready:
        logs=ROOT/"data";logs.mkdir(exist_ok=True)
        with (logs/"api.log").open("ab") as log:
            process=subprocess.Popen([str(interpreter),"-m","uvicorn","parkflow.backend:app","--host","127.0.0.1","--port",str(port),"--no-access-log"],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        for _ in range(60):
            time.sleep(.5)
            if probe(port,expected)=="ready":break
            if process.poll() is not None:raise RuntimeError("API dừng khi khởi động. Xem data/api.log.")
        else:raise RuntimeError("API chưa sẵn sàng. Xem data/api.log.")
    cmd=[str(interpreter),"-m","parkflow.desktop"]
    if args.kiosk:cmd.append("--kiosk")
    return subprocess.run(cmd,cwd=ROOT,env={**os.environ,"PARKFLOW_API_URL":f"http://127.0.0.1:{port}"}).returncode

if __name__=="__main__":
    try:sys.exit(main())
    except (RuntimeError,OSError,subprocess.CalledProcessError) as exc:
        print("ParkFlow:",exc,file=sys.stderr);sys.exit(1)

