#!/usr/bin/env python3
"""End-to-end tests for the devport CLI.

Run with:  python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "devport")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def port_open(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


class DevportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="devport-test-")
        self.db = os.path.join(self.tmp, "registry.db")
        self.dir = os.path.join(self.tmp, "app")
        os.makedirs(self.dir)
        self.env = {**os.environ, "DEVPORT_DB": self.db}
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cli(self, *args, cwd=None, check=True):
        r = subprocess.run(
            [CLI, *args], cwd=cwd or self.dir, env=self.env, capture_output=True, text=True
        )
        if check and r.returncode != 0:
            self.fail(f"devport {' '.join(args)} failed ({r.returncode}):\n{r.stderr}{r.stdout}")
        return r

    def list_json(self):
        return json.loads(self.cli("list", "--json").stdout)

    def start_server(self, port, cwd):
        p = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.procs.append(p)
        deadline = time.time() + 5
        while time.time() < deadline:
            if port_open(port):
                return p
            time.sleep(0.05)
        self.fail(f"server did not start on port {port}")

    def wait_for_status(self, name, status, timeout=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            rows = {p["name"]: p for p in self.list_json()["ports"]}
            if name in rows and rows[name]["status"] == status:
                return rows[name]
            time.sleep(0.1)
        self.fail(f"'{name}' never reached status {status}: {self.list_json()}")

    def db_exec(self, sql, params=()):
        con = sqlite3.connect(self.db)
        con.execute(sql, params)
        con.commit()
        con.close()

    # ------------------------------------------------------------------ tests

    def test_version(self):
        r = self.cli("--version")
        self.assertRegex(r.stdout.strip(), r"^devport \d+\.\d+\.\d+$")

    def test_reserve_is_stable_and_allocates_lowest_free_port(self):
        p1 = int(self.cli("reserve", "web-a").stdout)
        p2 = int(self.cli("reserve", "web-b").stdout)
        self.assertTrue(4200 <= p1 < p2 <= 4999, (p1, p2))
        self.assertEqual(int(self.cli("reserve", "web-a").stdout), p1)
        self.assertEqual(
            self.cli("get", "web-a", "--url").stdout.strip(), f"http://localhost:{p1}"
        )

        api = int(self.cli("reserve", "api-a", "--pool", "api").stdout)
        self.assertTrue(8200 <= api <= 8999)

        self.cli("release", "web-b")
        self.assertEqual(int(self.cli("reserve", "web-c").stdout), p2)

    def test_run_exports_env_and_propagates_exit_code(self):
        r = self.cli(
            "run", "runner", "--", "sh", "-c", 'echo "$PORT $DEVPORT_NAME $DEVPORT_URL"'
        )
        port = int(self.cli("get", "runner").stdout)
        self.assertEqual(r.stdout.strip(), f"{port} runner http://localhost:{port}")

        r = self.cli("run", "runner", "--", "sh", "-c", "exit 7", check=False)
        self.assertEqual(r.returncode, 7)

    def test_list_reports_live_and_dead(self):
        port = int(self.cli("reserve", "svc").stdout)
        self.assertEqual(self.list_json()["ports"][0]["status"], "dead")

        self.start_server(port, self.dir)
        row = self.wait_for_status("svc", "live")
        self.assertEqual(row["port"], port)

    def test_run_refuses_duplicate_instance_and_release_refuses_live(self):
        proc = subprocess.Popen(
            [CLI, "run", "dup", "--", "sh", "-c", 'exec python3 -m http.server "$PORT" --bind 127.0.0.1'],
            cwd=self.dir,
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.procs.append(proc)
        row = self.wait_for_status("dup", "live")

        r = self.cli("run", "dup", "--", "true", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("already running", r.stderr)

        r = self.cli("release", "dup", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("running", r.stderr)

        self.cli("release", "dup", "--force")
        self.assertEqual(self.list_json()["ports"], [])
        self.assertTrue(port_open(row["port"]))  # --force only frees the name

    def test_run_refuses_port_taken_by_foreign_process(self):
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        port = free_port()
        self.start_server(port, other)

        self.assertEqual(int(self.cli("reserve", "taken").stdout), 4200)
        self.db_exec("UPDATE ports SET port=? WHERE name='taken'", (port,))

        r = self.cli("run", "taken", "--", "true", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("in use by", r.stderr)

        row = self.wait_for_status("taken", "conflict")
        self.assertIn("pid", row["detail"])

    def test_adopt_registers_running_server(self):
        legacy = os.path.join(self.tmp, "legacy")
        os.makedirs(legacy)
        port = free_port()
        self.start_server(port, legacy)

        self.cli("adopt", "legacy", str(port))
        self.assertEqual(int(self.cli("get", "legacy").stdout), port)

        row = self.list_json()["ports"][0]
        self.assertEqual(os.path.realpath(row["cwd"]), os.path.realpath(legacy))
        self.assertEqual(row["status"], "live")

        r = self.cli("adopt", "legacy-two", str(port), check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("already registered", r.stderr)


if __name__ == "__main__":
    unittest.main()
