"""Company -> sector map, lifted from 01_portfolio_companies.md groupings.

Used so a senior can subscribe to a sector ("Defense & Aerospace") rather than
enumerate every company. Keep in sync if the portfolio file changes.
"""
from __future__ import annotations

COMPANY_SECTOR: dict[str, str] = {
    # Defense & Aerospace
    "Anduril": "Defense & Aerospace",
    "True Anomaly": "Defense & Aerospace",
    "Saronic": "Defense & Aerospace",
    "Mach Industries": "Defense & Aerospace",
    "ShieldAI": "Defense & Aerospace",
    "Impulse Space": "Defense & Aerospace",
    "Varda Space": "Defense & Aerospace",
    "Starcloud": "Defense & Aerospace",
    "SpaceX": "Defense & Aerospace",
    "Onodrim": "Defense & Aerospace",
    # AI/ML — Foundation Models & Labs
    "OpenAI": "AI Foundation Models",
    "Anthropic": "AI Foundation Models",
    "xAI": "AI Foundation Models",
    "SkildAI": "AI Foundation Models",
    "AMI Labs": "AI Foundation Models",
    # AI/ML — Compute & Infrastructure
    "Cerebras": "AI Compute & Infrastructure",
    "Tenstorrent": "AI Compute & Infrastructure",
    "Tensordyne": "AI Compute & Infrastructure",
    "MatX": "AI Compute & Infrastructure",
    "Ayar Labs": "AI Compute & Infrastructure",
    "Fluidstack": "AI Compute & Infrastructure",
    "NScale": "AI Compute & Infrastructure",
    "Hydra Host": "AI Compute & Infrastructure",
    # AI/ML — Applications & Tooling
    "Mercor": "AI Applications & Tooling",
    "Open Evidence": "AI Applications & Tooling",
    "Vercel": "AI Applications & Tooling",
    "Invisible": "AI Applications & Tooling",
    "Openteams": "AI Applications & Tooling",
    # Robotics & Embodied AI
    "1X": "Robotics & Embodied AI",
    "Neolix": "Robotics & Embodied AI",
    "Genki Robotics": "Robotics & Embodied AI",
    "Figure": "Robotics & Embodied AI",
    # Neuro-tech
    "Paradromics": "Neuro-tech",
    "Synchron": "Neuro-tech",
    # Crypto & Prediction Markets
    "Kalshi": "Crypto & Prediction Markets",
    "Polymarket": "Crypto & Prediction Markets",
    "Tether": "Crypto & Prediction Markets",
    "Kraken": "Crypto & Prediction Markets",
    # Energy & Industrials
    "Valar Atomics": "Energy & Industrials",
    "Vulcan Elements": "Energy & Industrials",
    "The Boring Company": "Energy & Industrials",
    "Fundamental Technologies": "Energy & Industrials",
    # Consumer & Health
    "Whoop": "Consumer & Health",
    # Fintech & Other
    "Erebor": "Fintech & Other",
    "PL&H": "Fintech & Other",
}


def sector_of(company: str | None) -> str | None:
    return COMPANY_SECTOR.get(company) if company else None
