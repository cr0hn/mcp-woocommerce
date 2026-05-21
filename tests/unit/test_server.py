"""Unit tests for MCP server tools."""
from __future__ import annotations

import pytest
import respx
import httpx

from mcp_woocommerce.server import (
    list_products,
    get_product,
    update_product,
    delete_product,
    batch_update_products,
    list_categories,
)

BASE = "https://teststore.example.com/wp-json/wc/v3"


# ---------------------------------------------------------------------------
# list_products tool
# ---------------------------------------------------------------------------

@respx.mock
async def test_list_products_returns_summary(sample_product):
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[sample_product]))
    result = await list_products()
    assert len(result) == 1
    p = result[0]
    assert p["id"] == 42
    assert p["name"] == "Los Reyes Magos en Moto"
    assert p["image_count"] == 2
    assert p["description_length"] > 0
    assert "categories" in p
    assert p["categories"][0]["slug"] == "camisetas-chico"


@respx.mock
async def test_list_products_empty():
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[]))
    result = await list_products()
    assert result == []


@respx.mock
async def test_list_products_passes_params():
    route = respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[]))
    await list_products(per_page=50, page=2, search="reyes", category_id=16, status="draft")
    url = str(route.calls[0].request.url)
    assert "per_page=50" in url
    assert "page=2" in url
    assert "search=reyes" in url
    assert "category=16" in url
    assert "status=draft" in url


# ---------------------------------------------------------------------------
# get_product tool
# ---------------------------------------------------------------------------

@respx.mock
async def test_get_product_full_response(sample_product):
    respx.get(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=sample_product))
    result = await get_product(42)
    assert result["id"] == 42
    assert len(result["images"]) == 2
    assert "description" in result
    assert "categories" in result
    assert result["permalink"] != ""


# ---------------------------------------------------------------------------
# update_product tool
# ---------------------------------------------------------------------------

@respx.mock
async def test_update_product_name(sample_product):
    updated = {**sample_product, "name": "Updated Title"}
    respx.put(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=updated))
    result = await update_product(product_id=42, name="Updated Title")
    assert result["name"] == "Updated Title"
    assert "name" in result["updated_fields"]


@respx.mock
async def test_update_product_categories(sample_product):
    updated = {**sample_product}
    respx.put(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=updated))
    result = await update_product(product_id=42, category_ids=[16, 17])
    assert "categories" in result["updated_fields"]


@respx.mock
async def test_update_product_images(sample_product):
    respx.put(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=sample_product))
    result = await update_product(product_id=42, image_ids=[101])
    assert "images" in result["updated_fields"]


@respx.mock
async def test_update_product_all_fields(sample_product):
    respx.put(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=sample_product))
    result = await update_product(
        product_id=42,
        name="New",
        description="<p>New desc</p>",
        short_description="Short",
        regular_price="19.00",
        status="draft",
        category_ids=[16],
        image_ids=[101, 102],
    )
    assert len(result["updated_fields"]) == 7


async def test_update_product_no_fields_returns_error():
    result = await update_product(product_id=42)
    assert "error" in result


# ---------------------------------------------------------------------------
# delete_product tool
# ---------------------------------------------------------------------------

@respx.mock
async def test_delete_to_trash(sample_product):
    trashed = {**sample_product, "status": "trash"}
    respx.delete(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=trashed))
    result = await delete_product(product_id=42, force=False)
    assert result["deleted"] is True
    assert result["permanent"] is False


@respx.mock
async def test_delete_permanently(sample_product):
    respx.delete(f"{BASE}/products/42").mock(return_value=httpx.Response(200, json=sample_product))
    result = await delete_product(product_id=42, force=True)
    assert result["permanent"] is True


# ---------------------------------------------------------------------------
# batch_update_products tool
# ---------------------------------------------------------------------------

@respx.mock
async def test_batch_update_returns_count():
    respx.post(f"{BASE}/products/batch").mock(
        return_value=httpx.Response(200, json={"update": [{"id": 1}, {"id": 2}]})
    )
    result = await batch_update_products([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
    assert result["updated_count"] == 2
    assert set(result["updated_ids"]) == {1, 2}


@respx.mock
async def test_batch_update_empty_result():
    respx.post(f"{BASE}/products/batch").mock(
        return_value=httpx.Response(200, json={"update": []})
    )
    result = await batch_update_products([])
    assert result["updated_count"] == 0
    assert result["updated_ids"] == []


# ---------------------------------------------------------------------------
# list_categories tool
# ---------------------------------------------------------------------------

@respx.mock
async def test_list_categories_shape():
    cats = [
        {"id": 16, "slug": "camisetas-chico", "name": "Chico", "count": 10, "parent": 0},
        {"id": 18, "slug": "camisetas-bebe", "name": "Bebé", "count": 5, "parent": 0},
    ]
    respx.get(f"{BASE}/products/categories").mock(return_value=httpx.Response(200, json=cats))
    result = await list_categories()
    assert len(result) == 2
    assert result[0]["id"] == 16
    assert result[0]["count"] == 10
    assert result[0]["parent"] == 0
