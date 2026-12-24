import asyncio
import json
import subprocess
import time
from pathlib import Path

import pytest
from playwright.async_api import async_playwright


@pytest.mark.asyncio
async def test_customer_account_switch_and_logout_never_show_stale_snapshots():
    base_url = "http://127.0.0.1:4173"
    pending = {"A": [], "B": []}
    seen = {"A": 0, "B": 0}
    gates = {"A": asyncio.Event(), "B": asyncio.Event()}
    logout_gate = asyncio.Event()
    logout_started = asyncio.Event()
    hold = {"A": True, "B": False, "logout": False}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        async def api(route):
            request = route.request
            path = request.url.replace(base_url, "")
            if path == "/api/customer-auth/me":
                await route.fulfill(status=401, json={"detail": "unauthenticated"})
            elif path == "/api/customer-auth/login":
                await route.fulfill(json={"user": {"id": "user-1", "email": "qa@example.test"}, "csrf_token": "test-csrf"})
            elif path == "/api/customer-auth/logout":
                logout_started.set()
                if hold["logout"]:
                    await logout_gate.wait()
                await route.fulfill(json={"ok": True})
            elif path == "/api/customer/v1/accounts":
                await route.fulfill(json={"items": [
                    {"id": "A", "display_name": "Compte A", "broker": "alpaca", "environment": "paper", "status": "active", "is_default": True, "created_at": None},
                    {"id": "B", "display_name": "Compte B", "broker": "alpaca", "environment": "paper", "status": "active", "is_default": False, "created_at": None},
                ]})
            elif path.startswith("/api/customer/v1/research/families"):
                await route.fulfill(json={"items": []})
            elif "/positions?" in path or "/orders?" in path or "/equity-history?" in path:
                account = "A" if "/accounts/A/" in path else "B"
                seen[account] += 1
                if hold[account]:
                    future = asyncio.get_running_loop().create_future()
                    pending[account].append((route, path, future))
                    await future
                if "/positions?" in path:
                    data = {"items": [{"id": 1, "captured_at": "2026-01-01T00:00:00Z", "symbol": f"{account}_ONLY", "quantity": "1", "market_value": "10", "average_entry_price": "10", "unrealized_pl": "0"}]}
                elif "/orders?" in path:
                    data = {"items": []}
                else:
                    data = {"items": [{"id": 1, "captured_at": "2026-01-01T00:00:00Z", "equity": "10", "cash": "10", "buying_power": "10", "source": account}]}
                await route.fulfill(json=data)
            else:
                await route.fulfill(status=404, json={"detail": "unmocked test endpoint"})

        async def release(account):
            held = pending[account][:]
            pending[account].clear()
            for route, path, future in held:
                future.set_result(True)
            # Let route handlers resume and complete.
            await page.wait_for_timeout(100)

        await page.route("**/api/**", api)
        await page.goto(base_url)
        await page.locator("#email").fill("qa@example.test")
        await page.locator("#password").fill("test-password")
        await page.get_by_role("button", name="Se connecter").click()

        await page.wait_for_function("() => document.querySelector('#account')?.value === 'A'")
        await page.wait_for_function("() => window.__unused === undefined")
        for _ in range(100):
            if len(pending["A"]) >= 3:
                break
            await page.wait_for_timeout(20)
        assert len(pending["A"]) == 3, f"Expected three held A requests, got {len(pending['A'])}"

        hold["B"] = True
        await page.locator("#account").select_option("B")
        for _ in range(100):
            if len(pending["B"]) >= 3:
                break
            await page.wait_for_timeout(20)
        assert len(pending["B"]) == 3, f"Expected three held B requests, got {len(pending['B'])}"
        assert await page.get_by_text("A_ONLY").count() == 0, "Previous account data remained visible during switch"

        await release("B")
        await page.get_by_text("B_ONLY").wait_for()
        hold["A"] = False
        await release("A")
        await page.wait_for_timeout(150)
        assert await page.get_by_text("A_ONLY").count() == 0, "Late A response overwrote account B"
        assert await page.get_by_text("B_ONLY").count() == 1

        # Start another account-B refresh, then delay logout's HTTP response.
        hold["B"] = True
        await page.get_by_role("button", name="Actualiser").click()
        for _ in range(100):
            if len(pending["B"]) >= 3:
                break
            await page.wait_for_timeout(20)
        assert len(pending["B"]) >= 3, "Refresh did not issue held B requests"
        hold["logout"] = True
        await page.get_by_role("button", name="Se déconnecter").click()
        await logout_started.wait()
        assert await page.get_by_text("B_ONLY").count() == 0, "Account data remained visible while logout was pending"
        hold["B"] = False
        await release("B")
        await page.wait_for_timeout(100)
        assert await page.get_by_text("B_ONLY").count() == 0, "Pending B response repopulated dashboard during logout"
        logout_gate.set()
        await page.get_by_role("heading", name="Votre espace d’investissement.").wait_for()
        assert await page.get_by_text("B_ONLY").count() == 0
        await browser.close()
