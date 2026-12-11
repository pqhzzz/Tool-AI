"""Exercise the HTTP workflow without changing the demo database."""
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app import accounts, agent, agent_store, config, db_ops
from app.main import app


class ReviewFlow(unittest.IsolatedAsyncioTestCase):
    async def test_accounts_and_review(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(config, "DB_PATH", str(Path(tmp) / "test.db")))
        agent_store.initialize()
        accounts.ensure_default_admin()
        with self.assertRaises(ValueError):
            accounts.set_account("other-admin", secrets.token_urlsafe(), "admin")
        admin = {"Authorization": "Bearer " + agent_store.provision("LAB-ADMIN")}
        client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"))
        body = {"username": "borrower", "password": secrets.token_urlsafe()}
        self.assertEqual((await client.post("/api/auth/accounts", headers=admin, json={**body, "role":"admin"})).status_code, 422)
        self.assertEqual((await client.post("/api/auth/accounts", headers=admin, json={**body, "role":"specialist", "username":"manager"})).status_code, 201)
        manager = {"Authorization": "Bearer " + agent_store.provision("manager")}
        self.assertEqual((await client.post("/api/auth/accounts", headers=manager, json=body)).status_code, 403)
        self.assertEqual((await client.post("/api/auth/accounts", headers=admin, json=body)).status_code, 201)
        self.assertEqual((await client.post("/api/auth/accounts", headers=admin, json=body)).status_code, 409)
        login = await client.post("/api/auth/login", json=body)
        member = {"Authorization": "Bearer " + login.json()["token"]}
        self.assertEqual((await client.post("/api/auth/accounts", headers=member, json=body)).status_code, 403)
        asset = db_ops.list_assets(status="available", borrowable=True, limit=1)[0]["asset_id"]
        data = {"asset_id": asset, "borrowed": "2026-12-11", "due": "2026-12-18"}
        pending = (await client.post("/api/loans", headers=member, json=data)).json()
        self.assertEqual(pending["status"], "pending")
        self.assertEqual((await client.get("/api/loans", headers=member)).json(), [])
        proposal = agent.Proposal("proposed", "create_loan", {"asset_id": asset}, "test")
        ticket = agent.ConfirmationGate().issue("manager", proposal)
        second = (await client.post("/api/agent/confirm", headers=manager, json={"token": ticket})).json()
        self.assertEqual(second["status"], "pending")
        review = "/api/loan-requests/{}/approved"
        self.assertEqual((await client.post(review.format(second["id"]), headers=manager)).status_code, 403)
        url = review.format(pending["request_id"])
        self.assertEqual((await client.post(url, headers=member)).status_code, 403)
        self.assertEqual((await client.post(url, headers=admin)).status_code, 200)
        self.assertEqual((await client.post(url, headers=admin)).status_code, 409)
        self.assertEqual(len((await client.get("/api/loans", headers=member)).json()), 1)
        self.assertEqual((await client.post(review.format(second["id"]), headers=admin)).status_code, 409)
        rejected = await client.post(f"/api/loan-requests/{second['id']}/rejected", headers=admin)
        self.assertEqual(rejected.json()["status"], "rejected")
