"""Unit tests for the audit logic in server.py."""
from __future__ import annotations

import pytest
import respx
import httpx

from mcp_woocommerce.server import _audit_product, audit_products

BASE = "https://teststore.example.com/wp-json/wc/v3"


# ---------------------------------------------------------------------------
# _audit_product — all individual issue types
# ---------------------------------------------------------------------------

_DEFAULT_IMAGES = [{"id": 1, "src": "https://cdn.example.com/img.jpg", "alt": ""}]
_DEFAULT_CATS = [{"id": 16, "slug": "camisetas-chico", "name": "Chico"}]
# Description must be > 100 chars to pass the length check
_LONG_DESC = "<p>Esta es una descripción suficientemente larga para pasar el check de longitud mínima de cien caracteres.</p>"


def _make(
    price: str = "14.00",
    description: str = _LONG_DESC,
    images: list | None = None,
    categories: list | None = None,
) -> dict:
    return {
        "id": 1,
        "name": "Test",
        "price": price,
        "description": description,
        # Use explicit None sentinel so empty list [] is preserved
        "images": _DEFAULT_IMAGES if images is None else images,
        "categories": _DEFAULT_CATS if categories is None else categories,
    }


def test_no_issues_clean_product():
    assert _audit_product(_make()) == []


def test_price_zero():
    issues = _audit_product(_make(price="0"))
    assert any("price" in i for i in issues)


def test_price_zero_string():
    issues = _audit_product(_make(price="0.00"))
    assert any("price" in i for i in issues)


def test_description_too_short():
    issues = _audit_product(_make(description="<p>Short.</p>"))
    assert any("description" in i for i in issues)


def test_description_empty():
    issues = _audit_product(_make(description=""))
    assert any("description" in i for i in issues)


def test_too_many_images():
    many_images = [{"id": i, "src": f"https://cdn.example.com/img{i}.jpg", "alt": ""} for i in range(10)]
    issues = _audit_product(_make(images=many_images))
    assert any("images" in i for i in issues)


def test_exactly_seven_images_ok():
    seven = [{"id": i, "src": f"https://cdn.example.com/img{i}.jpg", "alt": ""} for i in range(7)]
    issues = _audit_product(_make(images=seven))
    assert not any("images" in i for i in issues)


def test_ghost_image_as_main():
    ghost_imgs = [
        {"id": 1, "src": "https://cdn.example.com/ghost_front_base_whitebg.png", "alt": ""},
        {"id": 2, "src": "https://cdn.example.com/real.jpg", "alt": ""},
    ]
    issues = _audit_product(_make(images=ghost_imgs))
    assert any("ghost" in i for i in issues)


def test_ghost_not_main_is_ok():
    imgs = [
        {"id": 1, "src": "https://cdn.example.com/real.jpg", "alt": ""},
        {"id": 2, "src": "https://cdn.example.com/base_whitebg.png", "alt": ""},
    ]
    issues = _audit_product(_make(images=imgs))
    assert not any("ghost" in i for i in issues)


def test_no_categories():
    issues = _audit_product(_make(categories=[]))
    assert any("no category" in i for i in issues)


def test_nino_with_chico_forbidden():
    cats = [
        {"id": 16, "slug": "camisetas-chico", "name": "Chico"},
        {"id": 19, "slug": "camisetas-nino", "name": "Niño"},
    ]
    issues = _audit_product(_make(categories=cats))
    assert any("wrong category" in i for i in issues)


def test_nino_with_chica_forbidden():
    cats = [
        {"id": 17, "slug": "camisetas-chica", "name": "Chica"},
        {"id": 19, "slug": "camisetas-nino", "name": "Niño"},
    ]
    issues = _audit_product(_make(categories=cats))
    assert any("wrong category" in i for i in issues)


def test_bebe_with_chico_forbidden():
    cats = [
        {"id": 16, "slug": "camisetas-chico", "name": "Chico"},
        {"id": 18, "slug": "camisetas-bebe", "name": "Bebé"},
    ]
    issues = _audit_product(_make(categories=cats))
    assert any("wrong category" in i for i in issues)


def test_nino_alone_is_ok():
    cats = [{"id": 19, "slug": "camisetas-nino", "name": "Niño"}]
    issues = _audit_product(_make(categories=cats))
    assert not any("wrong category" in i for i in issues)


def test_chico_chica_together_is_ok():
    cats = [
        {"id": 16, "slug": "camisetas-chico", "name": "Chico"},
        {"id": 17, "slug": "camisetas-chica", "name": "Chica"},
    ]
    issues = _audit_product(_make(categories=cats))
    assert not any("wrong category" in i for i in issues)


def test_multiple_issues_reported():
    issues = _audit_product(_make(price="0", description="short desc", categories=[]))
    # price=0, description too short, no category
    assert len(issues) >= 3


# ---------------------------------------------------------------------------
# audit_products tool
# ---------------------------------------------------------------------------

@respx.mock
async def test_audit_all_ok():
    product = _make()  # uses _LONG_DESC (>100 chars) and default non-ghost image
    product["id"] = 10
    product["name"] = "Clean Product"
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[product]))

    result = await audit_products()
    assert result["total_products"] == 1
    assert result["ok"] == 1
    assert result["with_issues"] == 0
    assert result["fixes_applied"] == 0
    assert result["issues"] == []


@respx.mock
async def test_audit_detects_all_issue_types(product_list):
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=product_list))

    result = await audit_products()
    assert result["total_products"] == 3
    assert result["with_issues"] >= 2  # ghost + mixed cats products have issues


@respx.mock
async def test_audit_empty_store():
    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[]))

    result = await audit_products()
    assert result["total_products"] == 0
    assert result["ok"] == 0
    assert result["with_issues"] == 0


@respx.mock
async def test_audit_fix_images_applied(product_list):
    many_images = [{"id": i, "src": f"https://cdn.example.com/img{i}.jpg"} for i in range(10)]
    product_with_many = {**_make(images=many_images), "id": 77, "name": "Too Many Images"}

    respx.get(f"{BASE}/products").mock(return_value=httpx.Response(200, json=[product_with_many]))
    respx.post(f"{BASE}/products/batch").mock(
        return_value=httpx.Response(200, json={"update": [{"id": 77}]})
    )

    result = await audit_products(fix_images=True)
    assert result["fixes_applied"] == 1


@respx.mock
async def test_audit_fix_categories_applied(nino_mixed_cats_product):
    respx.get(f"{BASE}/products").mock(
        return_value=httpx.Response(200, json=[nino_mixed_cats_product])
    )
    respx.post(f"{BASE}/products/batch").mock(
        return_value=httpx.Response(200, json={"update": [{"id": 55}]})
    )

    result = await audit_products(fix_categories=True)
    assert result["fixes_applied"] == 1


@respx.mock
async def test_audit_no_fix_when_flags_false(nino_mixed_cats_product):
    respx.get(f"{BASE}/products").mock(
        return_value=httpx.Response(200, json=[nino_mixed_cats_product])
    )
    result = await audit_products(fix_images=False, fix_categories=False)
    assert result["fixes_applied"] == 0
    assert result["with_issues"] == 1
