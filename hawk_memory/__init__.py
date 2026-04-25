"""
hawk_memory — Python thin wrapper for hawk-memory Go SDK.

Usage:
    from hawk_memory import serve, MemoryClient

    # Start Unix Socket server (background)
    import threading
    t = threading.Thread(target=serve, daemon=True)
    t.start()

    # Go SDK uses this client via Unix Socket
    client = MemoryClient()
    client.Capture("hello world", agent_id="agent-1")
"""
