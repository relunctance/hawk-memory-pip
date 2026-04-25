"""
hawk_memory/unix_socket.py

Unix Socket JSON-RPC 2.0 server.
Listens on ~/.hawk/hawk-memory.sock and proxies to hawk-memory-api HTTP endpoints.
"""

import os
import sys
import json
import uuid
import socket
import logging
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)

SOCKET_PATH = Path.home() / ".hawk" / "hawk-memory.sock"
API_BASE = os.environ.get("HAWK_MEMORY_API_URL", "http://127.0.0.1:18360")

# ─── JSON-RPC error codes ────────────────────────────────────────────────────

ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -31000


# ─── Handler registry ─────────────────────────────────────────────────────────

def _ok(params: Any, rpc_id: str) -> Dict:
    return {"jsonrpc": "2.0", "id": rpc_id, "result": params}


def _err(code: int, message: str, rpc_id: str) -> Dict:
    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}}


class Handler:
    """Dispatches JSON-RPC methods to hawk-memory-api HTTP calls."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})

    # ─── ping ─────────────────────────────────────────────────────────────────

    def ping(self, params: Dict, rpc_id: str) -> Dict:
        try:
            r = self.session.get(f"{API_BASE}/health", timeout=2)
            if r.status_code == 200:
                return _ok({"ok": True, "status": "healthy"}, rpc_id)
            return _err(ERR_INTERNAL, f"health check failed: {r.status_code}", rpc_id)
        except requests.RequestException as e:
            return _err(ERR_INTERNAL, f"health check failed: {e}", rpc_id)

    # ─── capture ───────────────────────────────────────────────────────────────

    def capture(self, params: Dict, rpc_id: str) -> Dict:
        text = params.get("text", "")
        agent_id = params.get("agent_id", "")
        metadata = params.get("metadata", {})

        try:
            payload = {
                "texts": [text],
                "agent_id": agent_id,
                "metadata": metadata if metadata else [{}],
            }
            r = self.session.post(f"{API_BASE}/capture_batch", json=payload, timeout=10)
            r.raise_for_status()
            result = r.json()
            # Return the first memory_id and stored=true
            memory_ids = result.get("memory_ids", [])
            mid = memory_ids[0] if memory_ids else str(uuid.uuid4())
            return _ok({"id": mid, "stored": True}, rpc_id)
        except requests.RequestException as e:
            return _err(ERR_INTERNAL, f"capture failed: {e}", rpc_id)

    # ─── capture_batch ─────────────────────────────────────────────────────────

    def capture_batch(self, params: Dict, rpc_id: str) -> Dict:
        memories = params.get("memories", [])
        if not memories:
            return _ok([], rpc_id)

        texts = [m.get("text", "") for m in memories]
        agent_ids = [m.get("agent_id", "") for m in memories]
        metadata_list = [m.get("metadata", {}) for m in memories]

        try:
            payload = {
                "texts": texts,
                "agent_id": agent_ids[0] if agent_ids else "",
                "metadata": metadata_list,
            }
            r = self.session.post(f"{API_BASE}/capture_batch", json=payload, timeout=30)
            r.raise_for_status()
            result = r.json()
            memory_ids = result.get("memory_ids", [])
            return _ok(memory_ids, rpc_id)
        except requests.RequestException as e:
            return _err(ERR_INTERNAL, f"capture_batch failed: {e}", rpc_id)

    # ─── recall ────────────────────────────────────────────────────────────────

    def recall(self, params: Dict, rpc_id: str) -> Dict:
        query_vector = params.get("query_vector")
        query_text = params.get("query_text", "")
        agent_id = params.get("agent_id", "")
        top_k = params.get("top_k", 10)

        try:
            payload = {
                "query_text": query_text,
                "query_vector": query_vector,
                "agent_id": agent_id,
                "top_k": top_k,
                "use_fusion": True,
            }
            r = self.session.post(f"{API_BASE}/recall", json=payload, timeout=30)
            r.raise_for_status()
            result = r.json()
            memories = result.get("memories", [])

            recalls = []
            for m in memories:
                recalls.append({
                    "id": m.get("memory_id", ""),
                    "score": m.get("score", 0.0),
                    "text": m.get("text", ""),
                    "agent_id": m.get("agent_id", ""),
                    "metadata": m.get("metadata", {}),
                    "vector_score": m.get("vector_score", 0.0),
                    "kw_score": m.get("kw_score", 0.0),
                })
            return _ok(recalls, rpc_id)
        except requests.RequestException as e:
            return _err(ERR_INTERNAL, f"recall failed: {e}", rpc_id)

    # ─── delete ────────────────────────────────────────────────────────────────

    def delete(self, params: Dict, rpc_id: str) -> Dict:
        memory_id = params.get("id", "")
        if not memory_id:
            return _err(ERR_INVALID_PARAMS, "missing required param: id", rpc_id)
        try:
            r = self.session.delete(f"{API_BASE}/memories/{memory_id}", timeout=5)
            if r.status_code in (200, 204, 404):
                return _ok({"deleted": True}, rpc_id)
            return _err(ERR_INTERNAL, f"delete failed: {r.status_code}", rpc_id)
        except requests.RequestException as e:
            return _err(ERR_INTERNAL, f"delete failed: {e}", rpc_id)

    # ─── update ────────────────────────────────────────────────────────────────

    def update(self, params: Dict, rpc_id: str) -> Dict:
        memory_id = params.get("id", "")
        text = params.get("text", "")
        metadata = params.get("metadata", {})
        try:
            payload = {"text": text, "metadata": metadata}
            r = self.session.patch(f"{API_BASE}/memories/{memory_id}", json=payload, timeout=5)
            r.raise_for_status()
            return _ok({"updated": True}, rpc_id)
        except requests.RequestException as e:
            return _err(ERR_INTERNAL, f"update failed: {e}", rpc_id)

    # ─── embed_texts ───────────────────────────────────────────────────────────

    def embed_texts(self, params: Dict, rpc_id: str) -> Dict:
        texts = params.get("texts", [])
        if not texts:
            return _ok([], rpc_id)
        try:
            r = self.session.post(
                f"{API_BASE}/embed",
                json={"texts": texts},
                timeout=30,
            )
            r.raise_for_status()
            result = r.json()
            embeddings = result.get("embeddings", [])
            return _ok([{"embedding": emb} for emb in embeddings], rpc_id)
        except requests.RequestException as e:
            return _err(ERR_INTERNAL, f"embed_texts failed: {e}", rpc_id)


# ─── JSON-RPC dispatcher ──────────────────────────────────────────────────────

def handle_request(handler: Handler, raw: bytes) -> Optional[bytes]:
    try:
        req = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        resp = _err(ERR_INVALID_REQUEST, "Invalid JSON", None)
        return json.dumps(resp).encode("utf-8")

    # Batch request
    if isinstance(req, list):
        responses = []
        for item in req:
            resp = _dispatch(handler, item)
            if resp is not None:
                responses.append(resp)
        if not responses:
            return None
        return json.dumps(responses).encode("utf-8")

    # Single request
    resp = _dispatch(handler, req)
    return json.dumps(resp).encode("utf-8") if resp else None


def _dispatch(handler: Handler, req: Dict) -> Optional[Dict]:
    method = req.get("method")
    params = req.get("params", {})
    rpc_id = req.get("id")

    if method == "ping":
        return handler.ping(params, rpc_id)
    elif method == "capture":
        return handler.capture(params, rpc_id)
    elif method == "capture_batch":
        return handler.capture_batch(params, rpc_id)
    elif method == "recall":
        return handler.recall(params, rpc_id)
    elif method == "delete":
        return handler.delete(params, rpc_id)
    elif method == "update":
        return handler.update(params, rpc_id)
    elif method == "embed_texts":
        return handler.embed_texts(params, rpc_id)
    else:
        return _err(ERR_METHOD_NOT_FOUND, f"method not found: {method}", rpc_id)


# ─── Unix Socket server ───────────────────────────────────────────────────────

def serve(socket_path: str = str(SOCKET_PATH)):
    handler = Handler()

    # Ensure parent dir exists
    Path(socket_path).parent.mkdir(parents=True, exist_ok=True)

    # Remove existing socket file
    if os.path.exists(socket_path):
        os.unlink(socket_path)

    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(socket_path)
    server.listen(128)
    server.settimeout(1.0)  # Allow periodic checks for shutdown

    logger.info("hawk-memory Unix Socket server listening on %s", socket_path)

    shutdown = threading.Event()

    def worker(conn, addr):
        try:
            conn.settimeout(30.0)
            data = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
                # Try to parse to detect end of message (simple: recv all then decode)
                try:
                    # Handle batch: look for ] or } at top level
                    decoded = json.loads(data.decode("utf-8"))
                    # Complete JSON received
                    resp = handle_request(handler, data)
                    if resp:
                        conn.sendall(resp)
                    data = b""
                    # Only handle one request per connection (hawk usage pattern)
                    break
                except json.JSONDecodeError:
                    continue
        except socket.timeout:
            pass
        except Exception as e:
            logger.error("connection error: %s", e)
        finally:
            conn.close()

    threads: List[threading.Thread] = []

    while not shutdown.is_set():
        try:
            conn, addr = server.accept()
            t = threading.Thread(target=worker, args=(conn, addr), daemon=True)
            t.start()
            threads.append(t)
        except socket.timeout:
            continue
        except OSError as e:
            if not shutdown.is_set():
                logger.error("server accept error: %s", e)
            break

    server.close()
    os.unlink(socket_path)
    logger.info("hawk-memory Unix Socket server stopped")


def run():
    """CLI entry point: hawk-memory-server"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    serve()


if __name__ == "__main__":
    run()


# ─── MemoryClient (Go-side usage) ─────────────────────────────────────────────

class MemoryClient:
    """Minimal client matching internal/storage/client.go interface.

    Used by the Go binary via Unix Socket JSON-RPC.
    """

    def __init__(self, socket_path: str = str(SOCKET_PATH)):
        self.socket_path = socket_path
        self.timeout = 30.0

    def _call(self, method: str, params: dict = None) -> dict:
        req = {
            "jsonrpc": "2.0",
            "id": f"py-{os.getpid()}-{method}",
            "method": method,
        }
        if params:
            req["params"] = params

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self.socket_path)
            sock.sendall(json.dumps(req).encode("utf-8"))
            data = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                data += chunk
                try:
                    json.loads(data.decode("utf-8"))
                    break
                except json.JSONDecodeError:
                    continue
            return json.loads(data.decode("utf-8"))
        finally:
            sock.close()

    def Ping(self) -> bool:
        return self._call("ping").get("result", {}).get("ok", False)

    def Capture(self, text: str, agent_id: str = "", metadata: dict = None) -> dict:
        params = {"text": text, "agent_id": agent_id, "metadata": metadata or {}}
        return self._call("capture", params)

    def CaptureBatch(self, memories: list) -> list:
        return self._call("capture_batch", {"memories": memories})

    def Recall(self, query_text: str, query_vector: list = None,
               agent_id: str = "", top_k: int = 10) -> list:
        params = {
            "query_text": query_text,
            "query_vector": query_vector,
            "agent_id": agent_id,
            "top_k": top_k,
        }
        return self._call("recall", params)

    def Delete(self, id: str) -> bool:
        return self._call("delete", {"id": id})

    def Update(self, id: str, text: str, metadata: dict = None) -> bool:
        return self._call("update", {"id": id, "text": text, "metadata": metadata or {}})

    def EmbedTexts(self, texts: list) -> list:
        return self._call("embed_texts", {"texts": texts})
