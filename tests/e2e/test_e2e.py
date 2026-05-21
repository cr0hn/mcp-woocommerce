"""
End-to-end tests against a real WooCommerce instance.

Requires:
  - WOOCOMMERCE_URL pointing to a real store (https://...)
  - WOOCOMMERCE_CONSUMER_KEY (ck_...)
  - WOOCOMMERCE_CONSUMER_SECRET (cs_...)
  - Run with: pytest --e2e tests/e2e/

A test product is created, manipulated and then deleted to avoid leaving data behind.
"""
from __future__ import annotations

import pytest
from mcp_woocommerce import client as wc
from mcp_woocommerce.server import (
    list_products,
    get_product,
    update_product,
    delete_product,
    batch_update_products,
    list_categories,
    audit_products,
)

pytestmark = pytest.mark.e2e

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TEST_PRODUCT_NAME = "[MCP-E2E-TEST] Delete me"

async def _cleanup(product_id: int) -> None:
    try:
        await wc.delete_product(product_id, force=True)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Categories (read-only, safe to run first)
# ---------------------------------------------------------------------------

async def test_e2e_list_categories():
    cats = await list_categories()
    assert isinstance(cats, list)
    assert len(cats) > 0
    slugs = {c["slug"] for c in cats}
    # WooCommerce always has at least "uncategorized"
    assert any("uncategorized" in s or len(s) > 0 for s in slugs)


# ---------------------------------------------------------------------------
# Product CRUD lifecycle
# ---------------------------------------------------------------------------

@pytest.fixture
async def e2e_product():
    """Create a test product and delete it after the test."""
    import httpx
    from mcp_woocommerce.client import _base_url, _auth, TIMEOUT, _check
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        resp = await c.post(
            f"{_base_url()}/products",
            auth=_auth(),
            json={
                "name": TEST_PRODUCT_NAME,
                "status": "draft",
                "type": "simple",
                "regular_price": "9.99",
                "description": "<p>E2E test product — safe to delete.</p>",
                "categories": [],
            },
        )
    product = _check(resp)
    pid = product["id"]

    yield product

    await _cleanup(pid)


async def test_e2e_list_products_includes_drafts():
    products = await list_products(status="any", per_page=5)
    assert isinstance(products, list)
    # Each item should have the expected shape
    for p in products:
        assert "id" in p
        assert "name" in p
        assert "image_count" in p


async def test_e2e_get_product(e2e_product):
    pid = e2e_product["id"]
    result = await get_product(pid)
    assert result["id"] == pid
    assert TEST_PRODUCT_NAME in result["name"]
    assert "images" in result
    assert "description" in result


async def test_e2e_update_product_name(e2e_product):
    pid = e2e_product["id"]
    new_name = f"{TEST_PRODUCT_NAME} (updated)"
    result = await update_product(product_id=pid, name=new_name)
    assert result["name"] == new_name
    assert "name" in result["updated_fields"]

    # Verify the change persisted
    fetched = await get_product(pid)
    assert fetched["name"] == new_name


async def test_e2e_update_product_description(e2e_product):
    pid = e2e_product["id"]
    new_desc = "<p>Updated description for E2E test — long enough to pass validation.</p>"
    result = await update_product(product_id=pid, description=new_desc)
    assert "description" in result["updated_fields"]

    fetched = await get_product(pid)
    assert "Updated description" in fetched["description"]


async def test_e2e_update_product_price(e2e_product):
    pid = e2e_product["id"]
    result = await update_product(product_id=pid, regular_price="19.99")
    assert "regular_price" in result["updated_fields"]


async def test_e2e_batch_update(e2e_product):
    pid = e2e_product["id"]
    result = await batch_update_products([
        {"id": pid, "description": "<p>Batch updated description — long enough for the validation check.</p>"}
    ])
    assert result["updated_count"] == 1
    assert pid in result["updated_ids"]


async def test_e2e_audit_finds_no_issues_on_clean_product(e2e_product):
    """After updating with a proper description, audit should find no issues on this product."""
    pid = e2e_product["id"]
    await update_product(
        product_id=pid,
        description="<p>Good description that is definitely long enough to pass validation checks.</p>",
        regular_price="14.00",
    )
    result = await audit_products(status="draft", per_page=100)
    product_issues = [r for r in result["issues"] if r["id"] == pid]
    # Should not have desc/price issues after our update
    for issue_set in product_issues:
        assert not any("description" in i or "price" in i for i in issue_set["issues"])


async def test_e2e_delete_product(e2e_product):
    pid = e2e_product["id"]
    result = await delete_product(product_id=pid, force=True)
    assert result["deleted"] is True
    assert result["permanent"] is True

    # Verify it's gone
    from mcp_woocommerce.client import WooCommerceError
    with pytest.raises(WooCommerceError) as exc_info:
        await get_product(pid)
    assert exc_info.value.status == 404
