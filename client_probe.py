import json, sys, subprocess, os, uuid

def rpc_call(proc, method, params=None):
    rid = str(uuid.uuid4())
    msg = {"jsonrpc":"2.0","id":rid,"method":method,"params":params or {}}
    proc.stdin.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
    proc.stdin.flush()
    line = proc.stdout.readline().decode("utf-8").strip()
    return rid, json.loads(line)

if __name__ == "__main__":
    # شغّل السيرفر في وضع stdio كعملية ابن
    proc = subprocess.Popen(
        [sys.executable, "mcp_server.py"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    try:
        print("tools/list =>")
        _, r = rpc_call(proc, "tools/list"); print(json.dumps(r, ensure_ascii=False, indent=2))

        print("\nresources/list =>")
        _, r = rpc_call(proc, "resources/list"); print(json.dumps(r, ensure_ascii=False, indent=2))

        print("\nquery pending sales =>")
        _, r = rpc_call(proc, "resources/query", {"resource":"sales","filters":{"status":"pending"}})
        print(json.dumps(r, ensure_ascii=False, indent=2))

        print("\nnotify =>")
        _, r = rpc_call(proc, "tools/call", {"tool":"send_notification","arguments":{
            "channel":"email","subject":"Payment Reminder","body":"Your invoice is pending.",
            "metadata":{"customer_id":"CUST-1002"}}})
        print(json.dumps(r, ensure_ascii=False, indent=2))

        print("\nupdate project =>")
        _, r = rpc_call(proc, "tools/call", {"tool":"update_record","arguments":{
            "resource":"projects","id":"PRJ-7002","patch":{"stage":"in_progress"}}})
        print(json.dumps(r, ensure_ascii=False, indent=2))
    finally:
        proc.kill()