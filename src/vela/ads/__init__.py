"""Google Ads engine for Vela.

Submodules:
    config  environment loading and validation
    api     REST client (v26) with error mapping and retry
    auth    OAuth loopback flow and .env writing
    store   local ads database schema
"""

__all__ = ["api", "auth", "config", "store"]
