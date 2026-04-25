# hawk-memory-pip

> Python thin wrapper for hawk-memory. Install via pip, the Go binary is downloaded automatically.

## Install

```bash
pip install hawk-memory-pip
```

## Quick Start

```bash
# Start the hawk-memory service
hawk-memory start

# The service will:
# 1. Download the latest hawk-memory Go binary (~20MB)
# 2. Start the service on port 18360
```

## What it does

```
pip install hawk-memory-pip
  → Installs Python thin wrapper
  → Downloads Go binary to ~/.hawk/
  → Creates `hawk-memory` CLI in PATH
```

## Requirements

- Python 3.9+
- Internet connection (first run only, to download Go binary)

## For Users

If you just want to use hawk-memory, install this package. The Go binary is downloaded automatically on first run.

## For Contributors

- `hawk_memory/cli.py` - CLI entry point, downloads Go binary
- `hawk_memory/api.py` - Thin wrapper around hawk-memory HTTP API

The Go binary source code is in the private `hawk-memory` repository.

## License

Apache 2.0
