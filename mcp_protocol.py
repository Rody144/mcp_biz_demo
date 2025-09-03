# mcp_protocol.py
from typing import Any, Dict, List, Optional, Literal
from pydantic import BaseModel

# ---- JSON-RPC base ----
class RPCRequest(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str
    method: str
    params: Optional[Dict[str, Any]] = None

class RPCError(BaseModel):
    code: int
    message: str
    data: Optional[Any] = None

class RPCResponse(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str
    result: Optional[Any] = None
    error: Optional[RPCError] = None

# ---- MCP-like shapes ----
class ToolParam(BaseModel):
    name: str
    type: str
    required: bool = False
    description: Optional[str] = None

class ToolSpec(BaseModel):
    name: str
    description: str
    params: List[ToolParam]

class ResourceSpec(BaseModel):
    name: str
    description: str
    schema: Dict[str, Any]   # حقل→نوع/مثال

# استجابات منظمة
class ListToolsResult(BaseModel):
    tools: List[ToolSpec]

class ListResourcesResult(BaseModel):
    resources: List[ResourceSpec]