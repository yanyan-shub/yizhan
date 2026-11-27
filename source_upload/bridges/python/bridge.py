import json
import os
import sys
import time

PROTO = "yizhan/1"


def handle(req):
    op = req.get("op")
    if op == "hello":
        return {
            "hello": "world",
            "lang": "python",
            "version": sys.version.split()[0],
            "exe": sys.executable,
            "bits": 64 if sys.maxsize > 2 ** 32 else 32,
        }
    if op == "bye":
        return {"bye": True}
    if op == "call":
        method = req.get("method")
        params = req.get("params") or {}
        if method == "echo":
            return params
        if method == "add":
            return {"sum": params.get("a", 0) + params.get("b", 0)}
        if method == "sleep":
            seconds = float(params.get("seconds", 1))
            time.sleep(seconds)
            return {"slept": params.get("seconds")}
        if method == "fail":
            raise RuntimeError("bridge 故意失败：用来验证错误通道")
        if method == "crash":
            sys.stdout.flush()
            os._exit(3)
        raise ValueError("未知方法: " + str(method))
    raise ValueError("未知 op: " + str(op))


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("请求必须是 JSON 对象")
            rid = req.get("id")
            if req.get("proto") not in (None, PROTO):
                raise ValueError("协议版本不符: " + str(req.get("proto")))
            result = handle(req)
            emit({"proto": PROTO, "id": rid, "ok": True, "result": result})
        except Exception as exc:
            emit({"proto": PROTO, "id": rid, "ok": False, "error": {"kind": type(exc).__name__, "message": str(exc)}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
