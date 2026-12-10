# Backend checks

Plain scripts (no pytest needed). Run from the `backend/` folder with the project venv, one at a time:

    set PYTHONPATH=.
    venv\Scripts\python.exe tests\test_pricing.py

| Script | Covers |
|---|---|
| `test_pricing.py` | length-based prices, free daily credits, quotes, audio tools |
| `test_apikeys.py` | API keys: hashing, permissions, daily spending limit |
| `test_mcp.py` | the MCP connector over the real protocol (starts `e2e_backend.py` on a spare port) |
| `test_paddle.py`, `test_selfrefund.py`, `test_stripe.py` | payments and refunds |
| `test_routes.py`, `test_tools.py`, `test_aivideo.py`, `test_delete.py` | routes and tools |
| `check_site.py` | static checks of `website/` (links, canonicals, structured data, sitemap) |

All use a throwaway database. `test_tools.py` and `test_aivideo.py` call paid providers unless `OFFLINE=1` is set; set it.
`test_routes.py` expects a finished sample video in `storage/jobs/` (see the file's first lines).
