"""End-to-end test: create order, optimize route, ship, deliver, verify analytics."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.parse import urlparse, urlunparse
from urllib.request import Request, urlopen
from uuid import uuid4

import psycopg

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_port(host, port, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as sock:
            sock.settimeout(0.5)
            if sock.connect_ex((host, port)) == 0:
                return
        time.sleep(0.2)
    raise TimeoutError(f"Service did not open {host}:{port}")


def wait_http(url, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except (URLError, OSError):
            time.sleep(0.2)
    raise TimeoutError(f"HTTP service did not respond at {url}")


def request_json(method, url, body=None, token=None, expected=200):
    data = json.dumps(body).encode() if body is not None else None
    headers = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, data=data, headers=headers, method=method)
    with urlopen(req, timeout=10) as resp:
        assert resp.status == expected, f"{method} {url}: expected {expected}, got {resp.status}"
        raw = resp.read()
        return json.loads(raw) if raw else None


def find_binary(candidates):
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(f"None of these binaries exist: {candidates}")


def db_url_for(database):
    raw = os.environ.get("DATABASE_URL")
    if raw:
        parsed = urlparse(raw)
        return urlunparse(parsed._replace(path="/" + database))
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5432")
    user = os.environ.get("PGUSER", "kirimcerdas")
    password = os.environ.get("PGPASSWORD", "")
    sslmode = os.environ.get("PGSSLMODE", "disable")
    return f"postgres://{user}:{password}@{host}:{port}/{database}?sslmode={sslmode}"


def main():
    api_bin = find_binary([ROOT / ".dist" / "kirimcerdas-api.exe", ROOT / ".dist" / "kirimcerdas-api"])
    opt_bin = find_binary([
        ROOT / "optimizer" / "target" / "debug" / "kirimcerdas-optimizer.exe",
        ROOT / "optimizer" / "target" / "debug" / "kirimcerdas-optimizer",
        ROOT / "optimizer" / "target" / "release" / "kirimcerdas-optimizer.exe",
        ROOT / "optimizer" / "target" / "release" / "kirimcerdas-optimizer",
    ])

    temp_db = "kc_e2e_" + uuid4().hex[:12]
    admin_url = db_url_for(os.environ.get("PGDATABASE", "kirimcerdas"))
    e2e_url = db_url_for(temp_db)
    admin_password = "e2e-" + uuid4().hex

    procs = []
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{temp_db}"')
    try:
        with psycopg.connect(e2e_url, autocommit=True) as conn:
            for name in ("001_up.sql", "002_up.sql", "003_up.sql"):
                conn.execute((ROOT / "db" / name).read_text(encoding="utf-8"))

        api_port = free_port()
        opt_port = free_port()
        ana_port = free_port()

        env = os.environ.copy()
        env["DATABASE_URL"] = e2e_url
        env["KC_PASSWORD"] = admin_password
        env["API_ADDR"] = f"127.0.0.1:{api_port}"
        env["OPTIMIZER_ADDR"] = f"127.0.0.1:{opt_port}"
        env["OPTIMIZER_URL"] = f"http://127.0.0.1:{opt_port}/optimize"
        env["ANALYTICS_HOST"] = "127.0.0.1"
        env["ANALYTICS_PORT"] = str(ana_port)
        env["ANALYTICS_URL"] = f"http://127.0.0.1:{ana_port}/kpi"
        env["WEB_DIR"] = str(ROOT / "web")

        subprocess.run([str(api_bin), "create-user", "admin", "admin"], env=env, check=True)

        procs.append(subprocess.Popen([str(opt_bin)], env=env))
        procs.append(subprocess.Popen([sys.executable, str(ROOT / "analytics" / "server.py")], env=env))
        procs.append(subprocess.Popen([str(api_bin)], env=env))

        wait_port("127.0.0.1", opt_port)
        wait_port("127.0.0.1", ana_port)
        base = f"http://127.0.0.1:{api_port}"
        wait_http(f"{base}/health")

        health = request_json("GET", f"{base}/health")
        assert health == {"service": "api", "status": "ok"}, health

        login = request_json("POST", f"{base}/api/login", {"username": "admin", "password": admin_password})
        token = login["token"]
        assert login["role"] == "admin"

        warehouse = request_json(
            "POST", f"{base}/api/warehouses",
            {"name": "Gudang Surabaya", "latitude": -7.2575, "longitude": 112.7521},
            token=token, expected=201,
        )
        customer = request_json(
            "POST", f"{base}/api/customers",
            {"name": "Toko Maju", "latitude": -7.2892, "longitude": 112.7344},
            token=token, expected=201,
        )
        product = request_json(
            "POST", f"{base}/api/products",
            {"sku": "BRG-E2E", "name": "Beras Premium", "weight_kg": 10, "volume_m3": 0.02},
            token=token, expected=201,
        )
        vehicle = request_json(
            "POST", f"{base}/api/vehicles",
            {"warehouse_id": warehouse["id"], "plate": "L-1001-KC", "capacity_kg": 500, "capacity_m3": 3},
            token=token, expected=201,
        )

        stock = request_json(
            "POST", f"{base}/api/stock",
            {"warehouse_id": warehouse["id"], "product_id": product["id"], "units": 20},
            token=token, expected=200,
        )
        assert stock["units"] == 20, stock

        order = request_json(
            "POST", f"{base}/api/orders",
            {
                "warehouse_id": warehouse["id"],
                "customer_id": customer["id"],
                "items": [{"product_id": product["id"], "units": 5}],
            },
            token=token, expected=201,
        )

        plan_items = request_json("GET", f"{base}/api/planning", token=token)
        assert len(plan_items) == 1 and plan_items[0]["id"] == order["id"], plan_items
        assert float(plan_items[0]["kg"]) == 50.0, plan_items

        opt = request_json(
            "POST", f"{base}/api/optimize",
            {
                "depot": [warehouse["latitude"], warehouse["longitude"]],
                "stops": [{
                    "point": [customer["latitude"], customer["longitude"]],
                    "load": [float(plan_items[0]["kg"]), float(plan_items[0]["m3"])],
                    "window": [0, 480],
                }],
                "vehicles": [[float(vehicle["capacity_kg"]), float(vehicle["capacity_m3"])]],
                "speed": 40,
            },
            token=token, expected=200,
        )
        assert opt["routes"] == [[0]] and opt["unassigned"] == [], opt
        distance_km = float(opt["distance_km"][0])
        assert distance_km > 0, opt

        shipment = request_json(
            "POST", f"{base}/api/shipments",
            {
                "vehicle_id": vehicle["id"],
                "due_at": "2099-12-31T23:59:59Z",
                "distance_km": distance_km,
                "cost_idr": 150000,
                "order_ids": [order["id"]],
            },
            token=token, expected=201,
        )

        request_json("PATCH", f"{base}/api/shipments/{shipment['id']}", {"status": "dispatched"}, token=token, expected=204)
        request_json("PATCH", f"{base}/api/shipments/{shipment['id']}", {"status": "delivered"}, token=token, expected=204)

        kpis = request_json("GET", f"{base}/api/analytics", token=token, expected=200)
        assert len(kpis) == 7, kpis
        today = kpis[-1]
        assert today["delivered"] == 1, today
        assert today["on_time"] == 100.0, today
        assert abs(today["utilization"] - 10.0) < 0.01, today
        assert today["cost_per_km"] > 0, today
        print(f"E2E OK: order={order['id']} shipment={shipment['id']} distance_km={distance_km:.2f} delivered={today['delivered']} on_time={today['on_time']}")
    finally:
        for proc in reversed(procs):
            proc.terminate()
        for proc in reversed(procs):
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute(f"""
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = %s AND pid <> pg_backend_pid()
            """, (temp_db,))
            admin.execute(f'DROP DATABASE IF EXISTS "{temp_db}"')


if __name__ == "__main__":
    main()
