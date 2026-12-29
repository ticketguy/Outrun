"""Idempotent reference-universe population for Outrun's canonical intelligence registry.

This module seeds canonical reference metadata (issuers, central banks, venues,
currencies, commodities, digital assets, equities, indices, sovereign debt,
instruments, markets, and authoritative data sources).

IMPORTANT: Reference records are explicitly marked with
``{"record_origin": "reference_catalog", "live_observation": False}``.
This module NEVER fabricates market prices, observations, or live events;
actual observations and events are gathered autonomously by ingestion adapters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from outrun.db.models import (
    AssetRecord,
    DataSourceRecord,
    InstrumentAssetRecord,
    InstrumentRecord,
    IssuerRecord,
    MarketRecord,
    VenueRecord,
    utc_now,
)

REFERENCE_SOURCE_ID = "source:outrun-reference-catalog"
REFERENCE_META: dict[str, Any] = {
    "record_origin": "reference_catalog",
    "live_observation": False,
}


@dataclass(slots=True)
class PopulationStats:
    created: dict[str, int] = field(default_factory=dict)
    updated: dict[str, int] = field(default_factory=dict)
    unchanged: dict[str, int] = field(default_factory=dict)

    def bump(self, bucket: str, entity_type: str) -> None:
        target = getattr(self, bucket)
        target[entity_type] = target.get(entity_type, 0) + 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "created": dict(self.created),
            "updated": dict(self.updated),
            "unchanged": dict(self.unchanged),
            "total_created": sum(self.created.values()),
            "total_updated": sum(self.updated.values()),
            "total_unchanged": sum(self.unchanged.values()),
        }


DATA_SOURCES: list[dict[str, Any]] = [
    {
        "id": REFERENCE_SOURCE_ID,
        "name": "Outrun Canonical Reference Catalog",
        "source_type": "research_provider",
        "publisher": "Outrun",
        "description": (
            "Static canonical reference metadata (ISO currencies, MIC venues, central banks, "
            "major assets/instruments). Not a source of live market observations."
        ),
        "reliability_tier": "secondary_aggregator",
        "default_evidence_status": "observed",
    },
    {
        "id": "source:kraken-public-api",
        "name": "Kraken Public Market Data API",
        "source_type": "exchange_feed",
        "publisher": "Payward, Inc. (Kraken)",
        "url": "https://api.kraken.com/0/public/Ticker",
        "description": "Official public Kraken exchange spot market data and pair metadata.",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "observed",
    },
    {
        "id": "source:coinbase-public-api",
        "name": "Coinbase Public Spot Price API",
        "source_type": "exchange_feed",
        "publisher": "Coinbase, Inc.",
        "url": "https://api.coinbase.com/v2/prices",
        "description": "Official public Coinbase spot market reference prices.",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "observed",
    },
    {
        "id": "source:ecb-fx-reference",
        "name": "European Central Bank Euro FX Reference Rates",
        "source_type": "central_bank",
        "publisher": "European Central Bank",
        "url": "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",
        "description": "Official daily Euro foreign exchange reference rates published by the ECB.",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "independently_verified",
    },
    {
        "id": "source:us-treasury-fiscal-data",
        "name": "U.S. Treasury Fiscal Data API",
        "source_type": "government_agency",
        "publisher": "U.S. Department of the Treasury",
        "url": "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/avg_interest_rates",
        "description": "Official average interest rates on U.S. marketable Treasury securities.",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "independently_verified",
    },
    {
        "id": "source:federal-reserve-rss",
        "name": "Federal Reserve Press Releases RSS",
        "source_type": "central_bank",
        "publisher": "Board of Governors of the Federal Reserve System",
        "url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "description": "Official Federal Reserve press releases, monetary policy, and enforcement.",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "independently_verified",
    },
    {
        "id": "source:ecb-press-rss",
        "name": "European Central Bank Press Releases RSS",
        "source_type": "central_bank",
        "publisher": "European Central Bank",
        "url": "https://www.ecb.europa.eu/rss/press.html",
        "description": "Official ECB monetary policy decisions and supervisory announcements.",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "independently_verified",
    },
    {
        "id": "source:sec-edgar",
        "name": "U.S. SEC EDGAR Company Registry",
        "source_type": "government_agency",
        "publisher": "U.S. Securities and Exchange Commission",
        "url": "https://www.sec.gov/files/company_tickers.json",
        "description": "Official SEC EDGAR CIK-to-issuer and ticker reference dataset.",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "independently_verified",
    },
    {
        "id": "source:fred-api",
        "name": "Federal Reserve Economic Data (FRED API)",
        "source_type": "central_bank",
        "publisher": "Federal Reserve Bank of St. Louis",
        "url": "https://api.stlouisfed.org/fred",
        "description": "Macroeconomic time series via official FRED REST API (requires API key).",
        "reliability_tier": "primary_authoritative",
        "default_evidence_status": "independently_verified",
    },
    {
        "id": "source:finnhub-api",
        "name": "Finnhub Market Data API",
        "source_type": "market_data_vendor",
        "publisher": "Finnhub",
        "url": "https://finnhub.io/api/v1/quote",
        "description": (
            "Global equities quote provider via official Finnhub API (requires API key)."
        ),
        "reliability_tier": "secondary_aggregator",
        "default_evidence_status": "observed",
    },
]

ISSUERS: list[dict[str, Any]] = [
    # Central banks & economic institutions
    {
        "id": "issuer:federal-reserve",
        "name": "Federal Reserve System",
        "legal_name": "Board of Governors of the Federal Reserve System",
        "issuer_type": "central_bank",
        "jurisdiction": "US",
        "website": "https://www.federalreserve.gov",
    },
    {
        "id": "issuer:ecb",
        "name": "European Central Bank",
        "legal_name": "European Central Bank",
        "issuer_type": "central_bank",
        "jurisdiction": "EU",
        "website": "https://www.ecb.europa.eu",
    },
    {
        "id": "issuer:bank-of-england",
        "name": "Bank of England",
        "legal_name": "Governor and Company of the Bank of England",
        "issuer_type": "central_bank",
        "jurisdiction": "GB",
        "website": "https://www.bankofengland.co.uk",
    },
    {
        "id": "issuer:bank-of-japan",
        "name": "Bank of Japan",
        "legal_name": "Bank of Japan",
        "issuer_type": "central_bank",
        "jurisdiction": "JP",
        "website": "https://www.boj.or.jp",
    },
    {
        "id": "issuer:us-treasury",
        "name": "U.S. Department of the Treasury",
        "legal_name": "United States Department of the Treasury",
        "issuer_type": "sovereign",
        "jurisdiction": "US",
        "website": "https://home.treasury.gov",
    },
    {
        "id": "issuer:us-bls",
        "name": "U.S. Bureau of Labor Statistics",
        "legal_name": "Bureau of Labor Statistics",
        "issuer_type": "institution",
        "jurisdiction": "US",
        "website": "https://www.bls.gov",
    },
    {
        "id": "issuer:us-sec",
        "name": "U.S. Securities and Exchange Commission",
        "legal_name": "U.S. Securities and Exchange Commission",
        "issuer_type": "institution",
        "jurisdiction": "US",
        "website": "https://www.sec.gov",
    },
    # Tokenized asset & stablecoin issuers / custodians
    {
        "id": "issuer:paxos-trust",
        "name": "Paxos Trust Company",
        "legal_name": "Paxos Trust Company, LLC",
        "issuer_type": "custodian",
        "jurisdiction": "US",
        "website": "https://paxos.com",
    },
    {
        "id": "issuer:circle-internet",
        "name": "Circle Internet Financial",
        "legal_name": "Circle Internet Financial, LLC",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "website": "https://www.circle.com",
    },
    # Major global equity issuers (reconciled with SEC EDGAR CIKs)
    {
        "id": "issuer:nvidia-corp",
        "name": "NVIDIA Corporation",
        "legal_name": "NVIDIA CORP",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "identifiers": {"cik": "0001045810"},
    },
    {
        "id": "issuer:apple-inc",
        "name": "Apple Inc.",
        "legal_name": "Apple Inc.",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "identifiers": {"cik": "0000320193"},
    },
    {
        "id": "issuer:microsoft-corp",
        "name": "Microsoft Corporation",
        "legal_name": "MICROSOFT CORP",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "identifiers": {"cik": "0000789019"},
    },
    {
        "id": "issuer:alphabet-inc",
        "name": "Alphabet Inc.",
        "legal_name": "Alphabet Inc.",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "identifiers": {"cik": "0001652044"},
    },
    {
        "id": "issuer:amazon-com",
        "name": "Amazon.com, Inc.",
        "legal_name": "AMAZON COM INC",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "identifiers": {"cik": "0001018724"},
    },
    {
        "id": "issuer:jpmorgan-chase",
        "name": "JPMorgan Chase & Co.",
        "legal_name": "JPMORGAN CHASE & CO",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "identifiers": {"cik": "0000019617"},
    },
    {
        "id": "issuer:exxon-mobil",
        "name": "Exxon Mobil Corporation",
        "legal_name": "EXXON MOBIL CORP",
        "issuer_type": "corporation",
        "jurisdiction": "US",
        "identifiers": {"cik": "0000034088"},
    },
    {
        "id": "issuer:tsmc",
        "name": "Taiwan Semiconductor Manufacturing",
        "legal_name": "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD",
        "issuer_type": "corporation",
        "jurisdiction": "TW",
        "identifiers": {"cik": "0001046179"},
    },
]

VENUES: list[dict[str, Any]] = [
    {
        "id": "venue:nasdaq",
        "name": "NASDAQ Stock Market",
        "venue_type": "exchange",
        "mic": "XNAS",
        "jurisdiction": "US",
        "timezone": "America/New_York",
    },
    {
        "id": "venue:nyse",
        "name": "New York Stock Exchange",
        "venue_type": "exchange",
        "mic": "XNYS",
        "jurisdiction": "US",
        "timezone": "America/New_York",
    },
    {
        "id": "venue:cme",
        "name": "CME Group",
        "venue_type": "exchange",
        "mic": "XCME",
        "jurisdiction": "US",
        "timezone": "America/Chicago",
    },
    {
        "id": "venue:lse",
        "name": "London Stock Exchange",
        "venue_type": "exchange",
        "mic": "XLON",
        "jurisdiction": "GB",
        "timezone": "Europe/London",
    },
    {
        "id": "venue:kraken",
        "name": "Kraken",
        "venue_type": "exchange",
        "jurisdiction": "US",
        "timezone": "UTC",
        "website": "https://www.kraken.com",
    },
    {
        "id": "venue:coinbase-exchange",
        "name": "Coinbase Exchange",
        "venue_type": "exchange",
        "jurisdiction": "US",
        "timezone": "UTC",
        "website": "https://www.coinbase.com",
    },
    {
        "id": "venue:ecb-fx-reference",
        "name": "ECB Euro FX Reference Fixing",
        "venue_type": "otc",
        "jurisdiction": "EU",
        "timezone": "Europe/Berlin",
        "operator_issuer_id": "issuer:ecb",
    },
]

ASSETS: list[dict[str, Any]] = [
    # Major currencies
    {
        "id": "asset:usd",
        "name": "US Dollar",
        "asset_class": "currency",
        "issuer_id": "issuer:federal-reserve",
        "identifiers": {"iso_4217": "USD"},
    },
    {
        "id": "asset:eur",
        "name": "Euro",
        "asset_class": "currency",
        "issuer_id": "issuer:ecb",
        "identifiers": {"iso_4217": "EUR"},
    },
    {
        "id": "asset:gbp",
        "name": "British Pound Sterling",
        "asset_class": "currency",
        "issuer_id": "issuer:bank-of-england",
        "identifiers": {"iso_4217": "GBP"},
    },
    {
        "id": "asset:jpy",
        "name": "Japanese Yen",
        "asset_class": "currency",
        "issuer_id": "issuer:bank-of-japan",
        "identifiers": {"iso_4217": "JPY"},
    },
    {
        "id": "asset:chf",
        "name": "Swiss Franc",
        "asset_class": "currency",
        "identifiers": {"iso_4217": "CHF"},
    },
    {
        "id": "asset:cad",
        "name": "Canadian Dollar",
        "asset_class": "currency",
        "identifiers": {"iso_4217": "CAD"},
    },
    {
        "id": "asset:aud",
        "name": "Australian Dollar",
        "asset_class": "currency",
        "identifiers": {"iso_4217": "AUD"},
    },
    {
        "id": "asset:cny",
        "name": "Chinese Renminbi Yuan",
        "asset_class": "currency",
        "identifiers": {"iso_4217": "CNY"},
    },
    # Major commodities
    {
        "id": "asset:gold",
        "name": "Gold",
        "asset_class": "commodity",
        "description": "Physical gold bullion (troy ounce economic asset).",
        "identifiers": {"iso_4217": "XAU"},
    },
    {
        "id": "asset:silver",
        "name": "Silver",
        "asset_class": "commodity",
        "identifiers": {"iso_4217": "XAG"},
    },
    {
        "id": "asset:wti-crude",
        "name": "WTI Crude Oil",
        "asset_class": "commodity",
        "identifiers": {"fred_series": "DCOILWTICO"},
    },
    {
        "id": "asset:brent-crude",
        "name": "Brent Crude Oil",
        "asset_class": "commodity",
        "identifiers": {"fred_series": "DCOILBRENTEU"},
    },
    {
        "id": "asset:natural-gas",
        "name": "Henry Hub Natural Gas",
        "asset_class": "commodity",
        "identifiers": {"fred_series": "DHHNGSP"},
    },
    {
        "id": "asset:copper",
        "name": "Copper",
        "asset_class": "commodity",
        "identifiers": {"fred_series": "PCOPPUSDM"},
    },
    # Digital assets
    {
        "id": "asset:btc",
        "name": "Bitcoin",
        "asset_class": "crypto",
        "description": "Canonical Bitcoin network digital asset.",
        "identifiers": {"symbol": "BTC", "kraken_asset": "XXBT"},
    },
    {
        "id": "asset:eth",
        "name": "Ethereum",
        "asset_class": "crypto",
        "description": "Canonical Ethereum network native asset (Ether).",
        "identifiers": {"symbol": "ETH", "kraken_asset": "XETH"},
    },
    {
        "id": "asset:sol",
        "name": "Solana",
        "asset_class": "crypto",
        "identifiers": {"symbol": "SOL", "kraken_asset": "SOL"},
    },
    {
        "id": "asset:usdc",
        "name": "USD Coin",
        "asset_class": "crypto",
        "issuer_id": "issuer:circle-internet",
        "identifiers": {"symbol": "USDC"},
    },
    # Global equities
    {
        "id": "asset:nvidia",
        "name": "NVIDIA",
        "asset_class": "equity",
        "issuer_id": "issuer:nvidia-corp",
        "description": "Canonical equity asset for NVIDIA Corporation.",
        "identifiers": {"cik": "0001045810", "primary_ticker": "NVDA"},
    },
    {
        "id": "asset:apple",
        "name": "Apple",
        "asset_class": "equity",
        "issuer_id": "issuer:apple-inc",
        "identifiers": {"cik": "0000320193", "primary_ticker": "AAPL"},
    },
    {
        "id": "asset:microsoft",
        "name": "Microsoft",
        "asset_class": "equity",
        "issuer_id": "issuer:microsoft-corp",
        "identifiers": {"cik": "0000789019", "primary_ticker": "MSFT"},
    },
    {
        "id": "asset:alphabet",
        "name": "Alphabet",
        "asset_class": "equity",
        "issuer_id": "issuer:alphabet-inc",
        "identifiers": {"cik": "0001652044", "primary_ticker": "GOOGL"},
    },
    {
        "id": "asset:amazon",
        "name": "Amazon",
        "asset_class": "equity",
        "issuer_id": "issuer:amazon-com",
        "identifiers": {"cik": "0001018724", "primary_ticker": "AMZN"},
    },
    {
        "id": "asset:jpmorgan",
        "name": "JPMorgan Chase",
        "asset_class": "equity",
        "issuer_id": "issuer:jpmorgan-chase",
        "identifiers": {"cik": "0000019617", "primary_ticker": "JPM"},
    },
    {
        "id": "asset:exxonmobil",
        "name": "Exxon Mobil",
        "asset_class": "equity",
        "issuer_id": "issuer:exxon-mobil",
        "identifiers": {"cik": "0000034088", "primary_ticker": "XOM"},
    },
    {
        "id": "asset:tsmc",
        "name": "TSMC",
        "asset_class": "equity",
        "issuer_id": "issuer:tsmc",
        "identifiers": {"cik": "0001046179", "primary_ticker": "TSM"},
    },
    # Financial indices
    {
        "id": "asset:sp500",
        "name": "S&P 500 Index",
        "asset_class": "index",
        "identifiers": {"fred_series": "SP500"},
    },
    {
        "id": "asset:nasdaq100",
        "name": "NASDAQ-100 Index",
        "asset_class": "index",
        "identifiers": {"fred_series": "NASDAQ100"},
    },
    {
        "id": "asset:vix",
        "name": "CBOE Volatility Index (VIX)",
        "asset_class": "index",
        "identifiers": {"fred_series": "VIXCLS"},
    },
    {
        "id": "asset:dxy",
        "name": "US Dollar Index",
        "asset_class": "index",
        "identifiers": {"fred_series": "DTWEXBGS"},
    },
    # Sovereign debt / bonds
    {
        "id": "asset:us-treasury-bills",
        "name": "U.S. Treasury Bills",
        "asset_class": "debt",
        "issuer_id": "issuer:us-treasury",
        "identifiers": {"treasury_security_desc": "Treasury Bills"},
    },
    {
        "id": "asset:us-treasury-notes",
        "name": "U.S. Treasury Notes",
        "asset_class": "debt",
        "issuer_id": "issuer:us-treasury",
        "identifiers": {"treasury_security_desc": "Treasury Notes"},
    },
    {
        "id": "asset:us-treasury-bonds",
        "name": "U.S. Treasury Bonds",
        "asset_class": "debt",
        "issuer_id": "issuer:us-treasury",
        "identifiers": {"treasury_security_desc": "Treasury Bonds"},
    },
    {
        "id": "asset:us-treasury-tips",
        "name": "U.S. Treasury Inflation-Protected Securities (TIPS)",
        "asset_class": "debt",
        "issuer_id": "issuer:us-treasury",
        "identifiers": {"treasury_security_desc": "Treasury Inflation-Protected Securities (TIPS)"},
    },
    {
        "id": "asset:us-10y-treasury",
        "name": "U.S. 10-Year Treasury Benchmark",
        "asset_class": "debt",
        "issuer_id": "issuer:us-treasury",
        "identifiers": {"fred_series": "DGS10"},
    },
    # Macroeconomic indicators
    {
        "id": "asset:us-fed-funds-rate",
        "name": "U.S. Effective Federal Funds Rate",
        "asset_class": "other",
        "issuer_id": "issuer:federal-reserve",
        "identifiers": {"fred_series": "DFF", "indicator_type": "policy_rate"},
    },
    {
        "id": "asset:us-cpi",
        "name": "U.S. Consumer Price Index (CPI-U)",
        "asset_class": "other",
        "issuer_id": "issuer:us-bls",
        "identifiers": {"fred_series": "CPIAUCSL", "indicator_type": "inflation"},
    },
]

INSTRUMENTS: list[dict[str, Any]] = [
    # Equities
    {
        "id": "instrument:nvda:nasdaq:equity",
        "name": "NVIDIA Common Stock (NASDAQ)",
        "kind": "equity",
        "symbol": "NVDA",
        "issuer_id": "issuer:nvidia-corp",
        "assets": [("asset:nvidia", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:aapl:nasdaq:equity",
        "name": "Apple Common Stock (NASDAQ)",
        "kind": "equity",
        "symbol": "AAPL",
        "issuer_id": "issuer:apple-inc",
        "assets": [("asset:apple", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:msft:nasdaq:equity",
        "name": "Microsoft Common Stock (NASDAQ)",
        "kind": "equity",
        "symbol": "MSFT",
        "issuer_id": "issuer:microsoft-corp",
        "assets": [("asset:microsoft", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:googl:nasdaq:equity",
        "name": "Alphabet Class A Common Stock (NASDAQ)",
        "kind": "equity",
        "symbol": "GOOGL",
        "issuer_id": "issuer:alphabet-inc",
        "assets": [("asset:alphabet", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:amzn:nasdaq:equity",
        "name": "Amazon Common Stock (NASDAQ)",
        "kind": "equity",
        "symbol": "AMZN",
        "issuer_id": "issuer:amazon-com",
        "assets": [("asset:amazon", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:jpm:nyse:equity",
        "name": "JPMorgan Chase Common Stock (NYSE)",
        "kind": "equity",
        "symbol": "JPM",
        "issuer_id": "issuer:jpmorgan-chase",
        "assets": [("asset:jpmorgan", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:xom:nyse:equity",
        "name": "Exxon Mobil Common Stock (NYSE)",
        "kind": "equity",
        "symbol": "XOM",
        "issuer_id": "issuer:exxon-mobil",
        "assets": [("asset:exxonmobil", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:tsm:nyse:equity",
        "name": "TSMC American Depositary Shares (NYSE)",
        "kind": "equity",
        "symbol": "TSM",
        "issuer_id": "issuer:tsmc",
        "assets": [("asset:tsmc", "underlying", Decimal("1"))],
    },
    # Tokenized gold backed by physical gold (demonstrates issuer/custodian != underlying asset)
    {
        "id": "instrument:paxg:tokenized-gold",
        "name": "Paxos Gold (PAXG Tokenized Gold)",
        "kind": "tokenized_asset",
        "symbol": "PAXG",
        "issuer_id": "issuer:paxos-trust",
        "custodian_id": "issuer:paxos-trust",
        "description": (
            "ERC-20 token representing one fine troy ounce of London Good Delivery gold."
        ),
        "assets": [("asset:gold", "underlying", Decimal("1"))],
    },
    # Digital asset spot instruments
    {
        "id": "instrument:btc:spot",
        "name": "Bitcoin Spot",
        "kind": "spot",
        "symbol": "BTC",
        "assets": [("asset:btc", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:eth:spot",
        "name": "Ethereum Spot",
        "kind": "spot",
        "symbol": "ETH",
        "assets": [("asset:eth", "underlying", Decimal("1"))],
    },
    {
        "id": "instrument:sol:spot",
        "name": "Solana Spot",
        "kind": "spot",
        "symbol": "SOL",
        "assets": [("asset:sol", "underlying", Decimal("1"))],
    },
    # Currency pair instruments (multi-asset: base underlying + quote currency)
    {
        "id": "instrument:eur-usd:fx",
        "name": "EUR/USD Foreign Exchange Spot",
        "kind": "spot",
        "symbol": "EUR/USD",
        "assets": [
            ("asset:eur", "underlying", Decimal("1")),
            ("asset:usd", "quote", Decimal("1")),
        ],
    },
    {
        "id": "instrument:eur-gbp:fx",
        "name": "EUR/GBP Foreign Exchange Reference",
        "kind": "spot",
        "symbol": "EUR/GBP",
        "assets": [
            ("asset:eur", "underlying", Decimal("1")),
            ("asset:gbp", "quote", Decimal("1")),
        ],
    },
    {
        "id": "instrument:eur-jpy:fx",
        "name": "EUR/JPY Foreign Exchange Reference",
        "kind": "spot",
        "symbol": "EUR/JPY",
        "assets": [
            ("asset:eur", "underlying", Decimal("1")),
            ("asset:jpy", "quote", Decimal("1")),
        ],
    },
    {
        "id": "instrument:eur-chf:fx",
        "name": "EUR/CHF Foreign Exchange Reference",
        "kind": "spot",
        "symbol": "EUR/CHF",
        "assets": [
            ("asset:eur", "underlying", Decimal("1")),
            ("asset:chf", "quote", Decimal("1")),
        ],
    },
]

MARKETS: list[dict[str, Any]] = [
    # Equities
    {
        "id": "market:nvda:nasdaq",
        "instrument_id": "instrument:nvda:nasdaq:equity",
        "venue_id": "venue:nasdaq",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "NVDA",
        "market_type": "equity",
    },
    {
        "id": "market:aapl:nasdaq",
        "instrument_id": "instrument:aapl:nasdaq:equity",
        "venue_id": "venue:nasdaq",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "AAPL",
        "market_type": "equity",
    },
    {
        "id": "market:msft:nasdaq",
        "instrument_id": "instrument:msft:nasdaq:equity",
        "venue_id": "venue:nasdaq",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "MSFT",
        "market_type": "equity",
    },
    {
        "id": "market:jpm:nyse",
        "instrument_id": "instrument:jpm:nyse:equity",
        "venue_id": "venue:nyse",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "JPM",
        "market_type": "equity",
    },
    {
        "id": "market:xom:nyse",
        "instrument_id": "instrument:xom:nyse:equity",
        "venue_id": "venue:nyse",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "XOM",
        "market_type": "equity",
    },
    # Kraken spot markets (digital assets, tokenized gold, EUR/USD)
    {
        "id": "market:btc-usd:kraken",
        "instrument_id": "instrument:btc:spot",
        "venue_id": "venue:kraken",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "XXBTZUSD",
        "market_type": "spot",
    },
    {
        "id": "market:eth-usd:kraken",
        "instrument_id": "instrument:eth:spot",
        "venue_id": "venue:kraken",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "XETHZUSD",
        "market_type": "spot",
    },
    {
        "id": "market:sol-usd:kraken",
        "instrument_id": "instrument:sol:spot",
        "venue_id": "venue:kraken",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "SOLUSD",
        "market_type": "spot",
    },
    {
        "id": "market:paxg-usd:kraken",
        "instrument_id": "instrument:paxg:tokenized-gold",
        "venue_id": "venue:kraken",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "PAXGUSD",
        "market_type": "spot",
    },
    {
        "id": "market:eur-usd:kraken",
        "instrument_id": "instrument:eur-usd:fx",
        "venue_id": "venue:kraken",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "ZEURZUSD",
        "market_type": "spot",
    },
    # Coinbase spot markets (enables cross-venue comparison with Kraken)
    {
        "id": "market:btc-usd:coinbase",
        "instrument_id": "instrument:btc:spot",
        "venue_id": "venue:coinbase-exchange",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "BTC-USD",
        "market_type": "spot",
    },
    {
        "id": "market:eth-usd:coinbase",
        "instrument_id": "instrument:eth:spot",
        "venue_id": "venue:coinbase-exchange",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "ETH-USD",
        "market_type": "spot",
    },
    {
        "id": "market:sol-usd:coinbase",
        "instrument_id": "instrument:sol:spot",
        "venue_id": "venue:coinbase-exchange",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "SOL-USD",
        "market_type": "spot",
    },
    # ECB FX Reference markets
    {
        "id": "market:eur-usd:ecb",
        "instrument_id": "instrument:eur-usd:fx",
        "venue_id": "venue:ecb-fx-reference",
        "quote_currency": "USD",
        "quote_asset_id": "asset:usd",
        "venue_symbol": "EUR/USD",
        "market_type": "otc",
    },
    {
        "id": "market:eur-gbp:ecb",
        "instrument_id": "instrument:eur-gbp:fx",
        "venue_id": "venue:ecb-fx-reference",
        "quote_currency": "GBP",
        "quote_asset_id": "asset:gbp",
        "venue_symbol": "EUR/GBP",
        "market_type": "otc",
    },
    {
        "id": "market:eur-jpy:ecb",
        "instrument_id": "instrument:eur-jpy:fx",
        "venue_id": "venue:ecb-fx-reference",
        "quote_currency": "JPY",
        "quote_asset_id": "asset:jpy",
        "venue_symbol": "EUR/JPY",
        "market_type": "otc",
    },
    {
        "id": "market:eur-chf:ecb",
        "instrument_id": "instrument:eur-chf:fx",
        "venue_id": "venue:ecb-fx-reference",
        "quote_currency": "CHF",
        "quote_asset_id": "asset:chf",
        "venue_symbol": "EUR/CHF",
        "market_type": "otc",
    },
]


def _merge_dict(
    existing: dict[str, Any] | None, incoming: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    merged = dict(existing or {})
    changed = False
    for key, val in incoming.items():
        if merged.get(key) != val:
            merged[key] = val
            changed = True
    return merged, changed


def populate_reference_universe(session: Session) -> PopulationStats:
    """Idempotently populate and reconcile Outrun's canonical reference universe."""

    stats = PopulationStats()
    now = utc_now()

    # 1. Data sources
    for item in DATA_SOURCES:
        existing = session.get(DataSourceRecord, item["id"])
        if existing is None:
            session.add(
                DataSourceRecord(
                    id=item["id"],
                    name=item["name"],
                    source_type=item["source_type"],
                    publisher=item.get("publisher"),
                    url=item.get("url"),
                    description=item.get("description"),
                    reliability_tier=item["reliability_tier"],
                    default_evidence_status=item["default_evidence_status"],
                    is_active=True,
                    extra_metadata=dict(REFERENCE_META),
                    created_at=now,
                    updated_at=now,
                )
            )
            stats.bump("created", "data_source")
        else:
            changed = False
            for attr in ("name", "publisher", "url", "description"):
                val = item.get(attr)
                if val is not None and getattr(existing, attr) != val:
                    setattr(existing, attr, val)
                    changed = True
            if changed:
                existing.updated_at = now
                stats.bump("updated", "data_source")
            else:
                stats.bump("unchanged", "data_source")
    session.flush()

    # 2. Issuers & institutions
    for item in ISSUERS:
        existing = session.get(IssuerRecord, item["id"])
        incoming_ids = item.get("identifiers", {})
        if existing is None:
            session.add(
                IssuerRecord(
                    id=item["id"],
                    name=item["name"],
                    legal_name=item.get("legal_name"),
                    issuer_type=item["issuer_type"],
                    jurisdiction=item.get("jurisdiction"),
                    website=item.get("website"),
                    identifiers=dict(incoming_ids),
                    status="active",
                    source_id=REFERENCE_SOURCE_ID,
                    extra_metadata=dict(REFERENCE_META),
                    created_at=now,
                    updated_at=now,
                )
            )
            stats.bump("created", "issuer")
        else:
            merged_ids, ids_changed = _merge_dict(existing.identifiers, incoming_ids)
            if ids_changed:
                existing.identifiers = merged_ids
                existing.updated_at = now
                stats.bump("updated", "issuer")
            else:
                stats.bump("unchanged", "issuer")
    session.flush()

    # 3. Venues
    for item in VENUES:
        existing = session.get(VenueRecord, item["id"])
        if existing is None:
            session.add(
                VenueRecord(
                    id=item["id"],
                    name=item["name"],
                    venue_type=item["venue_type"],
                    mic=item.get("mic"),
                    jurisdiction=item.get("jurisdiction"),
                    website=item.get("website"),
                    timezone_name=item.get("timezone"),
                    operator_issuer_id=item.get("operator_issuer_id"),
                    identifiers={},
                    status="active",
                    source_id=REFERENCE_SOURCE_ID,
                    extra_metadata=dict(REFERENCE_META),
                    created_at=now,
                    updated_at=now,
                )
            )
            stats.bump("created", "venue")
        else:
            stats.bump("unchanged", "venue")
    session.flush()

    # 4. Assets
    for item in ASSETS:
        existing = session.get(AssetRecord, item["id"])
        incoming_ids = item.get("identifiers", {})
        if existing is None:
            session.add(
                AssetRecord(
                    id=item["id"],
                    name=item["name"],
                    asset_class=item["asset_class"],
                    issuer_id=item.get("issuer_id"),
                    description=item.get("description"),
                    identifiers=dict(incoming_ids),
                    status="active",
                    source_id=REFERENCE_SOURCE_ID,
                    extra_metadata=dict(REFERENCE_META),
                    created_at=now,
                    updated_at=now,
                )
            )
            stats.bump("created", "asset")
        else:
            merged_ids, ids_changed = _merge_dict(existing.identifiers, incoming_ids)
            if ids_changed:
                existing.identifiers = merged_ids
                existing.updated_at = now
                stats.bump("updated", "asset")
            else:
                stats.bump("unchanged", "asset")
    session.flush()

    # 5. Instruments & instrument-asset links
    for item in INSTRUMENTS:
        existing = session.get(InstrumentRecord, item["id"])
        if existing is None:
            session.add(
                InstrumentRecord(
                    id=item["id"],
                    name=item["name"],
                    kind=item["kind"],
                    symbol=item.get("symbol"),
                    issuer_id=item.get("issuer_id"),
                    custodian_id=item.get("custodian_id"),
                    description=item.get("description"),
                    identifiers={},
                    status="active",
                    source_id=REFERENCE_SOURCE_ID,
                    extra_metadata=dict(REFERENCE_META),
                    created_at=now,
                    updated_at=now,
                )
            )
            session.flush()
            stats.bump("created", "instrument")
        else:
            stats.bump("unchanged", "instrument")

        for asset_id, role, weight in item.get("assets", []):
            link_pk = (item["id"], asset_id)
            if session.get(InstrumentAssetRecord, link_pk) is None:
                session.add(
                    InstrumentAssetRecord(
                        instrument_id=item["id"],
                        asset_id=asset_id,
                        relationship_role=role,
                        weight=weight,
                        created_at=now,
                    )
                )
                stats.bump("created", "instrument_asset")
            else:
                stats.bump("unchanged", "instrument_asset")
    session.flush()

    # 6. Markets
    for item in MARKETS:
        existing = session.get(MarketRecord, item["id"])
        if existing is None:
            session.add(
                MarketRecord(
                    id=item["id"],
                    instrument_id=item["instrument_id"],
                    venue_id=item["venue_id"],
                    quote_currency=item["quote_currency"],
                    quote_asset_id=item.get("quote_asset_id"),
                    venue_symbol=item.get("venue_symbol"),
                    market_type=item["market_type"],
                    status="active",
                    source_id=REFERENCE_SOURCE_ID,
                    extra_metadata=dict(REFERENCE_META),
                    created_at=now,
                    updated_at=now,
                )
            )
            stats.bump("created", "market")
        else:
            stats.bump("unchanged", "market")

    session.commit()
    return stats
