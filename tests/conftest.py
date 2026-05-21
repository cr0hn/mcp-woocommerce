"""Shared fixtures and pytest configuration."""
from __future__ import annotations

import os
import pytest

# --- env vars for unit tests -------------------------------------------------
os.environ.setdefault("WOOCOMMERCE_URL", "https://teststore.example.com")
os.environ.setdefault("WOOCOMMERCE_CONSUMER_KEY", "ck_testkey")
os.environ.setdefault("WOOCOMMERCE_CONSUMER_SECRET", "cs_testsecret")

# --- marks -------------------------------------------------------------------
def pytest_configure(config):
    config.addinivalue_line("markers", "e2e: end-to-end tests that require real WooCommerce credentials")


def pytest_collection_modifyitems(config, items):
    """Skip e2e tests unless WC credentials are set and --e2e flag is passed."""
    run_e2e = config.getoption("--e2e", default=False)
    has_creds = all([
        os.environ.get("WOOCOMMERCE_URL", "").startswith("https://"),
        os.environ.get("WOOCOMMERCE_CONSUMER_KEY", "").startswith("ck_"),
        os.environ.get("WOOCOMMERCE_CONSUMER_SECRET", "").startswith("cs_"),
    ])
    skip_e2e = pytest.mark.skip(reason="E2E tests require --e2e flag and real WooCommerce credentials")
    for item in items:
        if "e2e" in item.keywords and (not run_e2e or not has_creds):
            item.add_marker(skip_e2e)


def pytest_addoption(parser):
    parser.addoption("--e2e", action="store_true", default=False, help="Run E2E tests against real WooCommerce")


# --- shared product fixtures -------------------------------------------------

@pytest.fixture
def sample_product() -> dict:
    return {
        "id": 42,
        "name": "Los Reyes Magos en Moto",
        "status": "publish",
        "price": "14.00",
        "regular_price": "14.00",
        "description": "<p>Tres reyes, una moto y ningún camello. La cabalgata del año.</p>",
        "short_description": "",
        "sku": "",
        "permalink": "https://teststore.example.com/reyes-moto",
        "categories": [{"id": 16, "slug": "camisetas-chico", "name": "Chico"}],
        "images": [
            {"id": 101, "src": "https://cdn.example.com/design-front.jpg", "alt": ""},
            {"id": 102, "src": "https://cdn.example.com/design-back.jpg", "alt": ""},
        ],
        "tags": [],
    }


@pytest.fixture
def ghost_product() -> dict:
    return {
        "id": 99,
        "name": "Ghost Product",
        "status": "publish",
        "price": "14.00",
        "description": "<p>Valid description with enough characters to pass the length check.</p>",
        "categories": [{"id": 16, "slug": "camisetas-chico", "name": "Chico"}],
        "images": [
            {"id": 200, "src": "https://cdn.example.com/05_bc3001_ghost_front_base_whitebg.png", "alt": ""},
            {"id": 201, "src": "https://cdn.example.com/design.jpg", "alt": ""},
        ],
        "tags": [],
    }


@pytest.fixture
def nino_mixed_cats_product() -> dict:
    return {
        "id": 55,
        "name": "Reyes — Niño/a",
        "status": "publish",
        "price": "14.00",
        "description": "<p>Valid description with enough characters for the length check to pass.</p>",
        "categories": [
            {"id": 16, "slug": "camisetas-chico", "name": "Chico"},
            {"id": 17, "slug": "camisetas-chica", "name": "Chica"},
            {"id": 19, "slug": "camisetas-nino", "name": "Niño"},
        ],
        "images": [{"id": 300, "src": "https://cdn.example.com/design.jpg", "alt": ""}],
        "tags": [],
    }


@pytest.fixture
def product_list(sample_product, ghost_product, nino_mixed_cats_product) -> list[dict]:
    return [sample_product, ghost_product, nino_mixed_cats_product]
