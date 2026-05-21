"""WooCommerce REST API v3 client."""
from __future__ import annotations

import os
from typing import Any

import httpx

TIMEOUT = httpx.Timeout(30.0)


class WooCommerceError(Exception):
    def __init__(self, status: int, message: str) -> None:
        self.status = status
        super().__init__(f"HTTP {status}: {message}")


def _get_config() -> tuple[str, str, str]:
    url = os.environ.get("WOOCOMMERCE_URL", "").rstrip("/")
    key = os.environ.get("WOOCOMMERCE_CONSUMER_KEY", "")
    secret = os.environ.get("WOOCOMMERCE_CONSUMER_SECRET", "")
    if not all([url, key, secret]):
        missing = [v for v, val in [
            ("WOOCOMMERCE_URL", url),
            ("WOOCOMMERCE_CONSUMER_KEY", key),
            ("WOOCOMMERCE_CONSUMER_SECRET", secret),
        ] if not val]
        raise RuntimeError(
            f"Missing environment variables: {', '.join(missing)}\n"
            "Set WOOCOMMERCE_URL, WOOCOMMERCE_CONSUMER_KEY and WOOCOMMERCE_CONSUMER_SECRET."
        )
    return url, key, secret


def _base_url() -> str:
    url, _, _ = _get_config()
    return f"{url}/wp-json/wc/v3"


def _auth() -> tuple[str, str]:
    _, key, secret = _get_config()
    return key, secret


def _check(resp: httpx.Response) -> dict | list:
    if resp.status_code >= 400:
        try:
            msg = resp.json().get("message", resp.text[:200])
        except Exception:
            msg = resp.text[:200]
        raise WooCommerceError(resp.status_code, msg)
    return resp.json()


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------

async def list_products(
    per_page: int = 20,
    page: int = 1,
    search: str = "",
    category: int | None = None,
    status: str = "publish",
) -> list[dict]:
    params: dict[str, Any] = {"per_page": per_page, "page": page, "status": status}
    if search:
        params["search"] = search
    if category is not None:
        params["category"] = category

    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        resp = await c.get(f"{_base_url()}/products", auth=_auth(), params=params)
    return _check(resp)  # type: ignore[return-value]


async def get_product(product_id: int) -> dict:
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        resp = await c.get(f"{_base_url()}/products/{product_id}", auth=_auth())
    return _check(resp)  # type: ignore[return-value]


async def update_product(product_id: int, data: dict) -> dict:
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        resp = await c.put(f"{_base_url()}/products/{product_id}", auth=_auth(), json=data)
    return _check(resp)  # type: ignore[return-value]


async def delete_product(product_id: int, force: bool = False) -> dict:
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        resp = await c.delete(
            f"{_base_url()}/products/{product_id}",
            auth=_auth(),
            params={"force": str(force).lower()},
        )
    return _check(resp)  # type: ignore[return-value]


async def batch_update_products(updates: list[dict]) -> dict:
    """
    Each update dict must have an 'id' key plus the fields to change.
    https://woocommerce.github.io/woocommerce-rest-api-docs/#batch-update-products
    """
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        resp = await c.post(
            f"{_base_url()}/products/batch",
            auth=_auth(),
            json={"update": updates},
        )
    return _check(resp)  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

async def list_categories(per_page: int = 100) -> list[dict]:
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        resp = await c.get(
            f"{_base_url()}/products/categories",
            auth=_auth(),
            params={"per_page": per_page},
        )
    return _check(resp)  # type: ignore[return-value]
