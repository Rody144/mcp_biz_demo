# MCP Biz Demo

A minimal business process server implementing a JSON-RPC protocol for resource management and tool invocation. Designed for easy integration, automation, and extensibility.

## Features

- **JSON-RPC 2.0 API** for querying and updating business resources.
- **Resource Management**: Customers, Sales, Projects.
- **Tooling**: Send notifications, update records.
- **Configurable Notification Sink**: Log, file, or stdout.
- **HTTP Mirror** for quick probing via REST.
- **Atomic Data Updates** for reliability.
- **Line-delimited JSON over STDIO** for scripting and automation.

## Directory Structure

```
client_probe.py           # Example client for probing the server via STDIO
config.example.json       # Example configuration file
mcp_protocol.py           # Protocol models and types
mcp_server.py             # Main server implementation (STDIO & HTTP)
requirements.txt          # Python dependencies
data/
  customers.json          # Sample customer data
  projects.json           # Sample project data
  sales.json              # Sample sales data
logs/
  server.log              # Server log output
```

## Getting Started

### 1. Install Dependencies

```sh
pip install -r requirements.txt
```

### 2. Configure

Copy config.example.json to `config.json` and adjust as needed:

```sh
cp config.example.json config.json
```

### 3. Run the Server

#### STDIO Mode (default)

```sh
python mcp_server.py
```

#### HTTP Mode

```sh
MCP_MODE=http python mcp_server.py
```

Server listens on `127.0.0.1:<http_port>` (default: 8088).

### 4. Probe with Example Client

```sh
python client_probe.py
```

## API Overview

### JSON-RPC Methods

- `tools/list` — List available tools.
- `resources/list` — List available resources.
- `resources/query` — Query resource items with filters.
- `resources/get` — Get a resource item by ID.
- `tools/call` — Invoke a tool (e.g., send notification, update record).

See mcp_protocol.py for full models and types.

### HTTP Endpoint

- `POST /rpc` — Accepts JSON-RPC requests (see `mcp_server.py`).

## Data Model

- **Customers**: `id`, `name`, `email`, `tier`
- **Sales**: `id`, `customer_id`, `amount`, `date`, `status`
- **Projects**: `id`, `customer_id`, `name`, `stage`, `pm`

Sample data in `data/`.

## Logging & Notifications

- Logs to server.log
- Notifications sink configurable via `config.json`

## Extending

- Add new tools/resources in mcp_server.py
- Protocol shapes in mcp_protocol.py

## License

MIT License. See LICENSE (add if needed).

---

For questions or contributions, open an issue or pull request.