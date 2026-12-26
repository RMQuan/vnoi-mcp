"""Trình duyệt giả: nói giao thức DevTools qua fd 3 và 4 (Windows: qua hai handle ghi trong tham số), theo kịch bản trong biến VNOI_TEST_SCRIPT.
Kịch bản là danh sách bước, mỗi lần được hỏi cookie thì sang bước kế:
  "anon" / "real" = trả về cookie đó, "none" = chưa có cookie, "closed" = hết cửa sổ, "quit" = tắt hẳn, "broken" = tắt ngay khi mở"""
import json
import os
import sys

steps = os.environ["VNOI_TEST_SCRIPT"].split(",")
with open(os.environ["VNOI_TEST_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\n")
buffer = b""
read_fd, write_fd = 3, 4
if sys.platform == "win32":
    import msvcrt
    handles = next(a for a in sys.argv if a.startswith("--remote-debugging-io-pipes=")).split("=")[1].split(",")
    read_fd, write_fd = msvcrt.open_osfhandle(int(handles[0]), os.O_RDONLY), msvcrt.open_osfhandle(int(handles[1]), 0)


def send(message):
    os.write(write_fd, json.dumps(message).encode() + b"\0")


while True:
    chunk = os.read(read_fd, 65536)
    if not chunk:
        break
    buffer += chunk
    while b"\0" in buffer:
        raw, buffer = buffer.split(b"\0", 1)
        request = json.loads(raw)
        send({"method": "Target.targetCreated", "params": {}})       # sự kiện chen ngang, phải bị bỏ qua
        result = {}
        if steps[0] == "broken" or steps[0] == "quit" and request["method"] != "Browser.getVersion":
            sys.exit()
        if request["method"] == "Target.getTargets":
            result = {"targetInfos": [] if steps[0] == "closed" else [{"type": "page"}]}
        elif request["method"] == "Storage.getCookies":
            step = steps[0] if len(steps) == 1 else steps.pop(0)
            result = {"cookies": [{"name": "sessionid", "domain": "evil.example", "value": "real"}]}
            if step in ("anon", "real"):
                result["cookies"].append({"name": "sessionid", "domain": "oj.vnoi.info", "value": step})
        send({"id": request["id"], "result": result})
        if request["method"] == "Browser.close":
            sys.exit()
