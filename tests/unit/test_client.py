"""Unit tests for the WooCommerce client."""
from __future__ import annotations

import os
import pytest
import respx
import httpx

from mcp_woocommerce.client import (
    WooCommerceError,
    _get_config,
    list_products,
    get_product,
    update_product,
    delete_product,
    batch_update_products,
    list_categories,
)

BASE = "https://teststore.example.com/wp-json/wc/v3"


# ---------------------------------------------------------------------------
# _get_config
# ---------------------------------------------------------------------------

def test_get_config_reads_env():
    url, key, secret = _get_config()
    assert url == "https://teststore.example.com"
    assert key == "ck_testkey"
    assert secret == "cs_testsecret"


def test_get_config_strips_trailing_slash(monkeypatch):
    monkeypatch.setenv("WOOCOMMERCE_URL", "https://mystore.com/")
    url, _, _ = _get_config()
    assert url == "https://mystore.com"


def test_get_config_raises_when_missing(monkeypatch):
    monkeypatch.delenv("WOOCOMMERCE_URL", raising=False)
    with pytest.raises(RuntimeError, match="WOOCOMMERCE_URL"):
        _get_config()


def test_get_config_raises_when_key_missing(monkeypatch):
    monkeypatch.delenv("WOOCOMMERCE_CONSUMER_KEY", raising=False)
    with pytest.raises(RuntimeError, match="WOOCOMMERCE_CONSUMER_KEY"):
        _get_config()


def test_get_config_raises_when_secret_missing(monkeypatch):
    monkeypatch.delenv("WOOCOMMERCE_CONSUMER_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="WOOCOMMERCE_CONSUMER_SECRET"):
        _get_config()


# ---------------------------------------------------------------------------
# list_products
# ---------------------------------------------------------------------------

@respx.mock
async def test_list_products_default_params(sample_product):
    route = respx.get(f"{BASE}/products").mock(
        return_value=httpx.Response(200, json=[sample_product])
    )
    result = await list_products()
    assert len(result) == 1
    assert result[0]["id"] == 42
    assert route.called


@respx.mock
async def test_list_products_with_search():
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[]))
    result = await list_products(search="reyes", per_page=5)
    assert result == []


@respx.mock
async def test_list_products_with_category():
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[]))
    result = await list_products(category=16)
    assert result == []


@respx.mock
async def test_list_products_http_error():
    respx.get(f"{BASE}/products").mock(
        return_value=httpx.Response(401, json={"message": "Unauthorized"})
    )
    with pytest.raises(WooCommerceError) as exc_info:
        await list_products()
    assert exc_info.value.status == 401
    assert "Unauthorized" in str(exc_info.value)


@respx.mock
async def test_list_products_500_error():
    respx.get(f"{BASE}/products").mock(
        return_value=httpx.Response(500, text="Internal Server Error")
    )
    with pytest.raises(WooCommerceError) as exc_info:
        await list_products()
    assert exc_info.value.status == 500


# ---------------------------------------------------------------------------
# get_product
# ---------------------------------------------------------------------------

@respx.mock
async def test_get_product_returns_full_data(sample_product):
    respx.get(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=sample_product))
    result = await get_product(42)
    assert result["id"] == 42
    assert result["name"] == "Los Reyes Magos en Moto"


@respx.mock
async def test_get_product_not_found():
    respx.get(f"{BASE}/products/9999").mock(
        return_value=httpx.Response(404, json={"message": "No route matched your URL"})
    )
    with pytest.raises(WooCommerceError) as exc_info:
        await get_product(9999)
    assert exc_info.value.status == 404


# ---------------------------------------------------------------------------
# update_product
# ---------------------------------------------------------------------------

@respx.mock
async def test_update_product_sends_correct_data(sample_product):
    updated = {**sample_product, "name": "New Title"}
    respx.put(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=updated))
    result = await update_product(42, {"name": "New Title"})
    assert result["name"] == "New Title"


@respx.mock
async def test_update_product_http_error():
    respx.put(f"{BASE}/products/42").mock(
        return_value=httpx.Response(400, json={"message": "Invalid data"})
    )
    with pytest.raises(WooCommerceError):
        await update_product(42, {"name": ""})


# ---------------------------------------------------------------------------
# delete_product
# ---------------------------------------------------------------------------

@respx.mock
async def test_delete_product_to_trash(sample_product):
    trashed = {**sample_product, "status": "trash"}
    route = respx.delete(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=trashed))
    result = await delete_product(42, force=False)
    assert result["status"] == "trash"
    assert "force=false" in str(route.calls[0].request.url).lower()


@respx.mock
async def test_delete_product_permanently(sample_product):
    route = respx.delete(f"{BASE}/products/42").mock(
        return_value=httpx.Response(200, json={**sample_product, "status": "trash"})
    )
    await delete_product(42, force=True)
    assert "force=true" in str(route.calls[0].request.url).lower()


@respx.mock
async def test_delete_product_not_found():
    respx.delete(f"{BASE}/products/9999").mock(
        return_value=httpx.Response(404, json={"message": "Not found"})
    )
    with pytest.raises(WooCommerceError):
        await delete_product(9999)


# ---------------------------------------------------------------------------
# batch_update_products
# ---------------------------------------------------------------------------

@respx.mock
async def test_batch_update_returns_updated_list():
    respx.post(f"{BASE}/products/batch").mock(
        return_value=httpx.Response(200, json={"update": [{"id": 1}, {"id": 2}]})
    )
    result = await batch_update_products([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
    assert result == {"update": [{"id": 1}, {"id": 2}]}


@respx.mock
async def test_batch_update_http_error():
    respx.post(f"{BASE}/products/batch").mock(
        return_value=httpx.Response(400, json={"message": "Bad batch"})
    )
    with pytest.raises(WooCommerceError):
        await batch_update_products([{"id": 1}])


# ---------------------------------------------------------------------------
# list_categories
# ---------------------------------------------------------------------------

@respx.mock
async def test_list_categories_returns_all():
    cats = [
        {"id": 16, "slug": "camisetas-chico", "name": "Chico", "count": 10, "parent": 0},
        {"id": 17, "slug": "camisetas-chica", "name": "Chica", "count": 8, "parent": 0},
    ]
    respx.get(f"{BASE}/products/categories").mock(return_value=httpx.Response(200, json=cats))
    result = await list_categories()
    assert len(result) == 2
    assert result[0]["slug"] == "camisetas-chico"


@respx.mock
async def test_list_categories_error():
    respx.get(f"{BASE}/products/categories").mock(
        return_value=httpx.Response(403, json={"message": "Forbidden"})
    )
    with pytest.raises(WooCommerceError):
        await list_categories()
