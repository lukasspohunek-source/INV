"""Brokers: 'sim' (local ledger) and 'alpaca' (Alpaca PAPER API only)."""


def make_broker(cfg, state_dir):
    if cfg["broker"] == "sim":
        from .sim import SimBroker
        return SimBroker(state_dir, cfg["starting_cash_usd"], cfg["costs"])
    if cfg["broker"] == "alpaca":
        from .alpaca import AlpacaPaperBroker
        return AlpacaPaperBroker()
    raise ValueError("unknown broker %r" % cfg["broker"])
