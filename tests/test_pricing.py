import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from horcrux import config, pricing


def test_sonnet_matches_slide_numbers():
    cost = pricing.call_cost(config.MODEL_SONNET, input_tokens=1000, output_tokens=1000)
    assert abs(cost.input_cost - 0.003) < 1e-9
    assert abs(cost.output_cost - 0.015) < 1e-9


def test_cache_read_is_discounted():
    full = pricing.call_cost(config.MODEL_SONNET, input_tokens=1000, output_tokens=0)
    cached = pricing.call_cost(config.MODEL_SONNET, input_tokens=1000, output_tokens=0, cache_read_tokens=1000)
    assert cached.input_cost < full.input_cost
    assert abs(cached.input_cost - full.input_cost * config.CACHE_READ_DISCOUNT) < 1e-9


def test_nova_lite_much_cheaper_than_sonnet():
    sonnet = pricing.call_cost(config.MODEL_SONNET, 1000, 1000).total_cost
    nova = pricing.call_cost(config.MODEL_NOVA_LITE, 1000, 1000).total_cost
    assert nova < sonnet / 10
