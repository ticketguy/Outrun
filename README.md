# Outrun

Outrun is a financial intelligence system that connects market structure, financial instruments, issuers, venues, economic events, and global developments into a shared, evidence-based intelligence layer.

It combines two capabilities:

- **Market intelligence (UMIN):** a canonical, instrument-agnostic view of assets, instruments, issuers, venues, markets, prices, liquidity, derivatives, tokenized assets, and their relationships.
- **Global event intelligence:** structured observation and analysis of economic, political, geopolitical, corporate, and other events, including their possible transmission into markets and their observed effects.

The system is designed to serve people and software through a user interface, public APIs, and MCP tools for AI agents.

## Engineering principles

1. An asset, an instrument, and a market are different entities.
2. A ticker or provider symbol is not a globally reliable identity.
3. Every observation retains provenance and timestamps.
4. Issuer claims, on-chain evidence, and independent verification remain distinguishable.
5. Correlation is not automatically causation.
6. Unknown or stale data is represented explicitly, never silently presented as current.
7. Read-only intelligence comes before any transaction or execution capability.

## Repository status

The first implementation step establishes the domain model and automated tests. The system will grow from working, verified capabilities rather than placeholder modules.

## Development

Requires Python 3.11 or later.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

python -m pip install -e ".[dev]"
pytest
```
