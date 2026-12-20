import httpx
import pytest

from app.main import app


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def login(client: httpx.AsyncClient, username: str, password: str = "demo1234") -> str:
    res = await client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["token"]


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_login_and_me(clean_db):
    async with make_client() as client:
        res = await client.post("/api/auth/login", json={"username": "lin", "password": "demo1234"})
        assert res.status_code == 200
        data = res.json()
        assert data["user"]["display_name"] == "林同学"
        assert data["user"]["role"] == "customer"
        me = await client.get("/api/me", headers=auth(data["token"]))
        assert me.status_code == 200
        assert me.json()["user"]["username"] == "lin"

        bad = await client.post("/api/auth/login", json={"username": "lin", "password": "wrong"})
        assert bad.status_code == 401
        unauth = await client.get("/api/sessions")
        assert unauth.status_code == 401


async def test_sessions_crud_and_role_guard(clean_db):
    async with make_client() as client:
        token = await login(client, "lin")
        created = await client.post("/api/sessions", headers=auth(token))
        assert created.status_code == 200
        session_id = created.json()["session"]["id"]
        assert created.json()["session"]["mode"] == "ai"

        listed = await client.get("/api/sessions", headers=auth(token))
        assert any(s["id"] == session_id for s in listed.json()["sessions"])

        messages = await client.get(f"/api/sessions/{session_id}/messages", headers=auth(token))
        assert messages.status_code == 200
        assert messages.json()["messages"] == []

        agent_token = await login(client, "xiaolin")
        forbidden = await client.get(f"/api/sessions/{session_id}", headers=auth(agent_token))
        assert forbidden.status_code == 403


async def test_me_orders_and_coupons(clean_db):
    async with make_client() as client:
        token = await login(client, "lin")
        orders = await client.get("/api/me/orders", headers=auth(token))
        assert orders.status_code == 200
        data = orders.json()
        tails = {o["order_no_tail"] for o in data["orders"]}
        assert tails == {"3892", "7603"}
        assert data["card"]["type"] == "orders"
        food_order = next(o for o in data["orders"] if o["order_no_tail"] == "3892")
        assert food_order["status"] == "shipping"
        assert food_order["shipment"]["carrier"] == "顺丰速运"

        coupons = await client.get("/api/me/coupons", headers=auth(token))
        assert coupons.status_code == 200
        coupon_list = coupons.json()["coupons"]
        assert len(coupon_list) == 1
        assert coupon_list[0]["title"] == "满 100 减 20"
        assert coupon_list[0]["claimed"] is False


async def test_handoff_queue_accept_and_end(clean_db):
    async with make_client() as client:
        customer = await login(client, "lin")
        agent = await login(client, "xiaolin")

        first = (await client.post("/api/sessions", headers=auth(customer))).json()["session"]
        second = (await client.post("/api/sessions", headers=auth(customer))).json()["session"]

        r1 = await client.post(f"/api/sessions/{first['id']}/handoff", headers=auth(customer))
        assert r1.status_code == 200
        assert r1.json()["result"]["queued"] is True
        assert r1.json()["result"]["position"] == 0
        assert r1.json()["session"]["mode"] == "queued"

        r2 = await client.post(f"/api/sessions/{second['id']}/handoff", headers=auth(customer))
        assert r2.json()["result"]["position"] == 1

        queue = (await client.get("/api/agent/queue", headers=auth(agent))).json()["queue"]
        assert [item["session_id"] for item in queue] == [first["id"], second["id"]]
        assert queue[0]["handoff_summary"]
        assert queue[1]["ahead_count"] == 1

        # 坐席离线时不能接入
        blocked = await client.post(f"/api/agent/sessions/{first['id']}/accept", headers=auth(agent))
        assert blocked.status_code == 400

        status_res = await client.patch(
            "/api/agent/status", headers=auth(agent), json={"status": "online"}
        )
        assert status_res.status_code == 200
        assert status_res.json()["user"]["agent_status"] == "online"

        accepted = await client.post(
            f"/api/agent/sessions/{first['id']}/accept", headers=auth(agent)
        )
        assert accepted.status_code == 200, accepted.text
        detail = accepted.json()
        assert detail["session"]["mode"] == "human"
        assert detail["session"]["agent"]["display_name"] == "小林"
        assert detail["session"]["handoff_summary"]
        assert any(
            m["sender_type"] == "system" and "已接入" in m["blocks"][0]["text"]
            for m in detail["messages"]
        )
        assert len(detail["orders"]) == 2

        queue_after = (await client.get("/api/agent/queue", headers=auth(agent))).json()["queue"]
        assert [item["session_id"] for item in queue_after] == [second["id"]]
        assert queue_after[0]["ahead_count"] == 0

        sent = await client.post(
            f"/api/agent/sessions/{first['id']}/messages",
            headers=auth(agent),
            json={"text": "你好，我是小林，正在为你处理。"},
        )
        assert sent.status_code == 200
        assert sent.json()["message"]["sender_type"] == "agent"
        assert sent.json()["message"]["sender_name"] == "小林"

        ended = await client.post(f"/api/agent/sessions/{first['id']}/end", headers=auth(agent))
        assert ended.status_code == 200
        assert ended.json()["session"]["mode"] == "ai"
        assert ended.json()["session"]["agent"] is None

        cancelled = await client.post(
            f"/api/sessions/{second['id']}/cancel-handoff", headers=auth(customer)
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["session"]["mode"] == "ai"
        queue_final = (await client.get("/api/agent/queue", headers=auth(agent))).json()["queue"]
        assert queue_final == []


async def test_seed_catalog_counts(clean_db):
    from sqlalchemy import func, select

    from app.db.session import SessionLocal
    from app.models import Product, ProductSku

    async with SessionLocal() as db:
        product_count = await db.scalar(select(func.count()).select_from(Product))
        sku_count = await db.scalar(select(func.count()).select_from(ProductSku))
    assert product_count == 100
    assert sku_count == 200


async def test_agent_max_concurrent_limit(clean_db):
    async with make_client() as client:
        customer = await login(client, "lin")
        agent = await login(client, "xiaozhou")
        await client.patch("/api/agent/status", headers=auth(agent), json={"status": "online"})

        session_ids = []
        for _ in range(3):
            sid = (await client.post("/api/sessions", headers=auth(customer))).json()["session"]["id"]
            session_ids.append(sid)
            await client.post(f"/api/sessions/{sid}/handoff", headers=auth(customer))

        for sid in session_ids[:2]:
            res = await client.post(f"/api/agent/sessions/{sid}/accept", headers=auth(agent))
            assert res.status_code == 200, res.text
        third = await client.post(
            f"/api/agent/sessions/{session_ids[2]}/accept", headers=auth(agent)
        )
        assert third.status_code == 400
        assert "并发" in third.json()["detail"]
