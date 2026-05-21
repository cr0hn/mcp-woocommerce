"""MCP server — WooCommerce tools."""
from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP

from . import client as wc

mcp = FastMCP(
    name="mcp-woocommerce",
    instructions=(
        "WooCommerce store management tools. "
        "Use these to list, inspect, update and delete products, "
        "and to audit the store for common issues. "
        "Requires WOOCOMMERCE_URL, WOOCOMMERCE_CONSUMER_KEY and "
        "WOOCOMMERCE_CONSUMER_SECRET environment variables."
    ),
)

# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------

@mcp.tool()
async def list_products(
    per_page: Annotated[int, "Number of products per page (max 100)"] = 20,
    page: Annotated[int, "Page number for pagination"] = 1,
    search: Annotated[str, "Search term to filter products by name or SKU"] = "",
    category_id: Annotated[int | None, "Filter by WooCommerce category ID"] = None,
    status: Annotated[str, "Product status: publish, draft, pending, private, any"] = "publish",
) -> list[dict]:
    """
    List products from the WooCommerce store.
    Returns id, name, status, price, categories, number of images and description length.
    """
    raw = await wc.list_products(
        per_page=per_page,
        page=page,
        search=search,
        category=category_id,
        status=status,
    )
    return [
        {
            "id": p["id"],
            "name": p["name"],
            "status": p["status"],
            "price": p.get("price", ""),
            "categories": [{"id": c["id"], "slug": c["slug"], "name": c["name"]} for c in p.get("categories", [])],
            "image_count": len(p.get("images", [])),
            "description_length": len((p.get("description") or "").strip()),
            "permalink": p.get("permalink", ""),
        }
        for p in raw
    ]


@mcp.tool()
async def get_product(
    product_id: Annotated[int, "WooCommerce product ID"],
) -> dict:
    """
    Get full details of a single WooCommerce product including images, description and categories.
    """
    p = await wc.get_product(product_id)
    return {
        "id": p["id"],
        "name": p["name"],
        "status": p["status"],
        "price": p.get("price", ""),
        "regular_price": p.get("regular_price", ""),
        "description": (p.get("description") or "").strip(),
        "short_description": (p.get("short_description") or "").strip(),
        "categories": [{"id": c["id"], "slug": c["slug"], "name": c["name"]} for c in p.get("categories", [])],
        "images": [{"id": img["id"], "src": img["src"], "alt": img.get("alt", "")} for img in p.get("images", [])],
        "tags": [t["name"] for t in p.get("tags", [])],
        "sku": p.get("sku", ""),
        "permalink": p.get("permalink", ""),
    }


@mcp.tool()
async def update_product(
    product_id: Annotated[int, "WooCommerce product ID to update"],
    name: Annotated[str | None, "New product name/title"] = None,
    description: Annotated[str | None, "New product description (HTML allowed)"] = None,
    short_description: Annotated[str | None, "New short description"] = None,
    regular_price: Annotated[str | None, "New regular price as string, e.g. '14.00'"] = None,
    status: Annotated[str | None, "New status: publish, draft, private"] = None,
    category_ids: Annotated[list[int] | None, "List of category IDs to assign (replaces existing)"] = None,
    image_ids: Annotated[list[int] | None, "List of image IDs to keep (replaces existing image list)"] = None,
) -> dict:
    """
    Update one or more fields of a WooCommerce product.
    Only the fields you provide will be changed — omitted fields stay as-is.
    """
    data: dict = {}
    if name is not None:
        data["name"] = name
    if description is not None:
        data["description"] = description
    if short_description is not None:
        data["short_description"] = short_description
    if regular_price is not None:
        data["regular_price"] = regular_price
    if status is not None:
        data["status"] = status
    if category_ids is not None:
        data["categories"] = [{"id": cid} for cid in category_ids]
    if image_ids is not None:
        data["images"] = [{"id": iid} for iid in image_ids]

    if not data:
        return {"error": "No fields provided to update."}

    updated = await wc.update_product(product_id, data)
    return {
        "id": updated["id"],
        "name": updated["name"],
        "status": updated["status"],
        "updated_fields": list(data.keys()),
    }


@mcp.tool()
async def delete_product(
    product_id: Annotated[int, "WooCommerce product ID to delete"],
    force: Annotated[bool, "True to permanently delete, False to move to trash"] = False,
) -> dict:
    """
    Delete a WooCommerce product. Set force=True to permanently delete (no trash).
    """
    result = await wc.delete_product(product_id, force=force)
    return {
        "id": result.get("id"),
        "name": result.get("name"),
        "status": result.get("status"),
        "deleted": True,
        "permanent": force,
    }


@mcp.tool()
async def batch_update_products(
    updates: Annotated[
        list[dict],
        "List of update objects. Each must have 'id' plus the fields to change. "
        "Example: [{'id': 123, 'description': 'New text', 'categories': [{'id': 16}]}]",
    ],
) -> dict:
    """
    Update multiple WooCommerce products in a single API call.
    Much faster than calling update_product repeatedly.
    Each item in the list must have an 'id' key.
    """
    result = await wc.batch_update_products(updates)
    updated = result.get("update", [])
    return {
        "updated_count": len(updated),
        "updated_ids": [p["id"] for p in updated],
    }


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

@mcp.tool()
async def list_categories(
    per_page: Annotated[int, "Number of categories to return (max 100)"] = 100,
) -> list[dict]:
    """
    List all WooCommerce product categories with their IDs and slugs.
    Useful before assigning categories to products.
    """
    cats = await wc.list_categories(per_page=per_page)
    return [
        {
            "id": c["id"],
            "name": c["name"],
            "slug": c["slug"],
            "count": c.get("count", 0),
            "parent": c.get("parent", 0),
        }
        for c in cats
    ]


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

_GHOST_KEYWORDS = ("ghost", "whitebg", "base_whitebg")

# Category rules: if a product is in X, it must NOT also be in forbidden slugs
_CATEGORY_RULES: dict[str, set[str]] = {
    "camisetas-nino": {"camisetas-chico", "camisetas-chica", "camisetas-bebe"},
    "camisetas-bebe": {"camisetas-chico", "camisetas-chica", "camisetas-nino"},
}


def _audit_product(p: dict) -> list[str]:
    issues: list[str] = []
    cats = {c["slug"] for c in p.get("categories", [])}
    images = p.get("images", [])
    desc = (p.get("description") or "").strip()
    price = float(p.get("price") or 0)

    if price == 0:
        issues.append("price is 0")

    if len(desc) < 100:
        issues.append(f"description too short ({len(desc)} chars, min 100)")

    if len(images) > 7:
        issues.append(f"too many images ({len(images)}, max 7)")

    if images and any(kw in images[0].get("src", "") for kw in _GHOST_KEYWORDS):
        issues.append("main image is a ghost/placeholder (no design visible)")

    if not cats:
        issues.append("no category assigned")

    for slug, forbidden in _CATEGORY_RULES.items():
        if slug in cats:
            wrong = cats & forbidden
            if wrong:
                issues.append(f"wrong category mix: '{slug}' product also has {sorted(wrong)}")

    return issues


@mcp.tool()
async def audit_products(
    per_page: Annotated[int, "Number of products to audit per page"] = 100,
    status: Annotated[str, "Product status to audit: publish, draft, any"] = "publish",
    fix_images: Annotated[bool, "Auto-fix: remove ghost images and reduce to 7 max"] = False,
    fix_categories: Annotated[bool, "Auto-fix: remove forbidden category combinations (e.g. niño + chico)"] = False,
) -> dict:
    """
    Audit all published WooCommerce products and report issues:
    - Description too short (< 100 chars)
    - Too many images (> 7)
    - Main image is a ghost/placeholder
    - Price is 0
    - No category assigned
    - Wrong category mix (e.g. niño product also tagged as chico/chica)

    Optionally auto-fix image and category issues with fix_images=True / fix_categories=True.
    """
    products = await wc.list_products(per_page=per_page, status=status)

    issues_report: list[dict] = []
    auto_fixes: list[dict] = []

    for p in products:
        issues = _audit_product(p)
        if issues:
            issues_report.append({"id": p["id"], "name": p["name"], "issues": issues})

            fix_data: dict = {"id": p["id"]}

            if fix_images:
                images = p.get("images", [])
                if len(images) > 7:
                    good = [img for img in images if not any(kw in img.get("src", "") for kw in _GHOST_KEYWORDS)]
                    selected = (good if good else images)[:7]
                    fix_data["images"] = [{"id": img["id"]} for img in selected]

            if fix_categories:
                cats = {c["slug"] for c in p.get("categories", [])}
                for slug, forbidden in _CATEGORY_RULES.items():
                    if slug in cats and cats & forbidden:
                        cat_id_map = {c["slug"]: c["id"] for c in p.get("categories", [])}
                        fix_data["categories"] = [{"id": cat_id_map[slug]}]
                        break

            if len(fix_data) > 1:
                auto_fixes.append(fix_data)

    fixes_applied = 0
    if auto_fixes:
        result = await wc.batch_update_products(auto_fixes)
        fixes_applied = len(result.get("update", []))

    ok_count = len(products) - len(issues_report)
    return {
        "total_products": len(products),
        "ok": ok_count,
        "with_issues": len(issues_report),
        "fixes_applied": fixes_applied,
        "issues": issues_report,
    }
