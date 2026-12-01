"""Google Ads engine for Vela.

Submodules:
    config     environment loading and validation
    api        REST client (v26) with error mapping and retry
    auth       OAuth loopback flow and .env writing
    store      local ads database schema
    offer      load one offer and its current term version
    econ       pilot economics and the hard bid boundary
    keywords   keyword sets with provenance
    creative   deterministic RSA templates and validation
    blueprint  immutable campaign blueprints
    deploy     validate-only, PAUSED staging and read-back
"""

__all__ = ["api", "auth", "config", "store", "offer", "econ", "keywords",
           "creative", "blueprint", "deploy"]
