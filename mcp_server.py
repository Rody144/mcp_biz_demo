# mcp_server.py
import sys, json, os, logging, threading
from typing import Any, Dict, List, Optional
from pathlib import Path
from datetime import datetime
import ujson

from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn

from mcp_protocol import (
    RPCRequest, RPCResponse, RPCError,
    ToolParam, ToolSpec, ResourceSpec,
    ListToolsResult, ListResourcesResult
)

# ---------- Logging ----------
LOG_DIR = Path("logs"); LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "server.log", encoding="utf-8"),
        logging.StreamHandler(sys.stderr)
    ],
)
logger = logging.getLogger("mcp")

# ---------- Config ----------
CONFIG_PATH = Path("config.json")
if CONFIG_PATH.exists():
    CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
else:
    CONFIG = {"data_dir": "data", "notify_sink": "log", "notify_file": "notifications.log", "http_port": 8088}

DATA_DIR = Path(CONFIG.get("data_dir", "data")).resolve()
NOTIFY_SINK = CONFIG.get("notify_sink", "log")
NOTIFY_FILE = Path(CONFIG.get("notify_file", "notifications.log")).resolve()
HTTP_PORT = int(CONFIG.get("http_port", 8088))

# ---------- Data Access Layer ----------
def _load_json(name: str) -> List[Dict[str, Any]]:
    p = DATA_DIR / f"{name}.json"
    if not p.exists():
        raise FileNotFoundError(f"Data file not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))

def _save_json(name: str, data: List[Dict[str, Any]]):
    p = DATA_DIR / f"{name}.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)  # atomic-ish

def list_resources() -> List[ResourceSpec]:
    return [
        ResourceSpec(
            name="customers",
            description="Customer directory (basic profile, tier).",
            schema={"id":"string","name":"string","email":"string","tier":"string"}
        ),
        ResourceSpec(
            name="sales",
            description="Sales ledger.",
            schema={"id":"string","customer_id":"string","amount":"number","date":"YYYY-MM-DD","status":"string"}
        ),
        ResourceSpec(
            name="projects",
            description="Customer projects portfolio.",
            schema={"id":"string","customer_id":"string","name":"string","stage":"string","pm":"string"}
        ),
    ]

def _query(data: List[Dict[str, Any]], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not filters: return data
    def ok(row):
        for k,v in filters.items():
            if k not in row: return False
            # match: exact or contains for strings, equality otherwise
            if isinstance(v, str) and isinstance(row[k], str):
                if v.lower() not in row[k].lower(): return False
            else:
                if row[k] != v: return False
        return True
    return [r for r in data if ok(r)]

# ---------- Tools ----------
TOOLS = [
    ToolSpec(
        name="send_notification",
        description="Send a business notification (customer/project/sales). Writes to sink (log/stdout/file).",
        params=[
            ToolParam(name="channel", type="string", required=True, description="email|slack|sms|internal"),
            ToolParam(name="subject", type="string", required=True),
            ToolParam(name="body", type="string", required=True),
            ToolParam(name="metadata", type="object", required=False, description="E.g. {'customer_id': 'CUST-1001'}")
        ]
    ),
    ToolSpec(
        name="update_record",
        description="Update a record in a resource by id. Returns the updated record.",
        params=[
            ToolParam(name="resource", type="string", required=True, description="customers|sales|projects"),
            ToolParam(name="id", type="string", required=True),
            ToolParam(name="patch", type="object", required=True, description="Partial fields to update")
        ]
    ),
]

VALID_RESOURCES = {"customers","sales","projects"}

def tool_send_notification(args: Dict[str,Any]) -> Dict[str,Any]:
    channel = args.get("channel")
    subject = args.get("subject")
    body = args.get("body")
    meta = args.get("metadata", {})

    if not channel or not subject or not body:
        raise ValueError("Missing required params: channel, subject, body")

    payload = {
        "ts": datetime.utcnow().isoformat()+"Z",
        "channel": channel,
        "subject": subject,
        "body": body,
        "metadata": meta
    }
    if NOTIFY_SINK == "log":
        logger.info("[NOTIFY] %s", payload)
    elif NOTIFY_SINK == "file":
        NOTIFY_FILE.parent.mkdir(parents=True, exist_ok=True)
        with NOTIFY_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False)+"\n")
    else:  # stdout
        print(json.dumps({"notify": payload}, ensure_ascii=False))
        sys.stdout.flush()

    return {"status":"sent","sink":NOTIFY_SINK,"at":payload["ts"]}

def tool_update_record(args: Dict[str,Any]) -> Dict[str,Any]:
    resource = args.get("resource")
    rid = args.get("id")
    patch = args.get("patch")
    if resource not in VALID_RESOURCES:
        raise ValueError(f"Invalid resource: {resource}")
    if not rid or not isinstance(patch, dict):
        raise ValueError("Missing required params: id, patch")

    rows = _load_json(resource)
    idx = next((i for i,r in enumerate(rows) if r.get("id")==rid), None)
    if idx is None:
        raise KeyError(f"Record not found: {resource}/{rid}")

    # basic guardrails: don't let id be overwritten
    if "id" in patch and patch["id"] != rid:
        raise ValueError("Cannot change primary key 'id'")

    rows[idx].update(patch)
    _save_json(resource, rows)
    logger.info("[UPDATE] %s/%s patch=%s", resource, rid, patch)
    return {"updated": rows[idx]}

TOOL_FUNCS = {
    "send_notification": tool_send_notification,
    "update_record": tool_update_record
}

# ---------- JSON-RPC core ----------
def _rpc_result(rid: str, result: Any) -> dict:
    return RPCResponse(id=rid, result=result).model_dump()

def _rpc_error(rid: str, code: int, message: str, data: Any=None) -> dict:
    return RPCResponse(id=rid, error=RPCError(code=code, message=message, data=data)).model_dump()

def handle_request(obj: Dict[str,Any]) -> Dict[str,Any]:
    try:
        req = RPCRequest(**obj)
    except Exception as e:
        return _rpc_error(str(obj.get("id","?")), -32700, "Parse/validation error", str(e))

    try:
        method = req.method
        params = req.params or {}

        # ---- Discovery ----
        if method == "tools/list":
            return _rpc_result(req.id, ListToolsResult(tools=TOOLS).model_dump())

        if method == "resources/list":
            return _rpc_result(req.id, ListResourcesResult(resources=list_resources()).model_dump())

        # ---- Resource ops ----
        if method == "resources/query":
            name = params.get("resource")
            filters = params.get("filters", {})
            if name not in VALID_RESOURCES:
                raise ValueError(f"Invalid resource: {name}")
            data = _load_json(name)
            return _rpc_result(req.id, {"resource": name, "count": len(data), "items": _query(data, filters)})

        if method == "resources/get":
            name = params.get("resource")
            rid = params.get("id")
            if name not in VALID_RESOURCES:
                raise ValueError(f"Invalid resource: {name}")
            if not rid:
                raise ValueError("Missing id")
            data = _load_json(name)
            item = next((r for r in data if r.get("id")==rid), None)
            if not item:
                raise KeyError(f"Not found: {name}/{rid}")
            return _rpc_result(req.id, {"resource": name, "item": item})

        # ---- Tools ----
        if method == "tools/call":
            tool = params.get("tool")
            arguments = params.get("arguments", {})
            if tool not in TOOL_FUNCS:
                raise ValueError(f"Unknown tool: {tool}")
            res = TOOL_FUNCS[tool](arguments)
            return _rpc_result(req.id, {"tool": tool, "data": res})

        # ---- Unknown ----
        raise ValueError(f"Unknown method: {method}")

    except KeyError as e:
        logger.warning("Not found: %s", e)
        return _rpc_error(req.id, -32004, "Not Found", str(e))
    except FileNotFoundError as e:
        logger.error("Data file missing: %s", e)
        return _rpc_error(req.id, -32044, "Data file missing", str(e))
    except ValueError as e:
        return _rpc_error(req.id, -32602, "Invalid params", str(e))
    except Exception as e:
        logger.exception("Unhandled error")
        return _rpc_error(req.id, -32603, "Internal error", str(e))

# ---------- STDIO loop ----------
def stdio_loop():
    """
    يقرا سطور JSON من stdin، ويرد بسطر JSON (JSON-RPC).
    كل سطر = رسالة كاملة (line-delimited JSON).
    """
    logger.info("STDIO loop started")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            obj = ujson.loads(line)
        except Exception as e:
            resp = _rpc_error("?", -32700, "Invalid JSON", str(e))
            print(ujson.dumps(resp), flush=True)
            continue
        resp = handle_request(obj)
        print(ujson.dumps(resp, ensure_ascii=False), flush=True)

# ---------- Optional HTTP for quick probing ----------
app = FastAPI(title="MCP Biz Demo (HTTP mirror)")

class HTTPReq(BaseModel):
    id: str
    method: str
    params: Optional[Dict[str, Any]] = None

@app.post("/rpc")
def http_rpc(req: HTTPReq):
    return handle_request({
        "jsonrpc": "2.0",
        "id": req.id,
        "method": req.method,
        "params": req.params or {}
    })

def run_http():
    uvicorn.run(app, host="127.0.0.1", port=HTTP_PORT, log_level="info")

if __name__ == "__main__":
    mode = os.environ.get("MCP_MODE", "stdio")  # stdio | http
    if mode == "http":
        run_http()
    else:
        stdio_loop()