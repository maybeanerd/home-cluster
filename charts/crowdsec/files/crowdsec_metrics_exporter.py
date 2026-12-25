#!/usr/bin/env python3
"""CrowdSec LAPI SQLite -> Prometheus exporter (read-only).

Mounts the CrowdSec LAPI PVC read-only and exposes per-IP alert / request /
decision metrics (country, ASN, user agent, target host) for Grafana.

Alerts are enriched with the most common target host seen for the same source
IP within +/-1h of the alert timestamp (the events table has no FK to alerts).

The LAPI HTTP API is deliberately not used: its machine credentials are
auto-generated per-pod and cannot be shared with a second consumer.

Stdlib only. Cardinality capped per metric family; CAPI blocklist decisions
(~15k churn entries) are excluded (they remain visible via cs_* metrics).
"""

import json
import os
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.1.0"

DB_PATH = os.environ.get("CROWDSEC_DB_PATH", "/var/lib/crowdsec/data/crowdsec.db")
BIND_HOST = os.environ.get("BIND_HOST", "0.0.0.0")
BIND_PORT = int(os.environ.get("BIND_PORT", "8080"))
ALERT_WINDOW_DAYS = os.environ.get("ALERT_WINDOW_DAYS", "30")
EVENT_WINDOW_HOURS = os.environ.get("EVENT_WINDOW_HOURS", "168")
USERAGENT_TOP_N = int(os.environ.get("USERAGENT_TOP_N", "25"))
MAX_IP_HOST_SERIES = int(os.environ.get("MAX_IP_HOST_SERIES", "200"))
MAX_ALERT_SERIES = int(os.environ.get("MAX_ALERT_SERIES", "500"))
MAX_DECISION_SERIES = int(os.environ.get("MAX_DECISION_SERIES", "500"))
MAX_EVENTS_SCAN = int(os.environ.get("MAX_EVENTS_SCAN", "5000"))


def log(msg):
    sys.stderr.write("[crowdsec-exporter] %s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), msg))
    sys.stderr.flush()


def esc(value):
    if value is None:
        return ""
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def metric(name, labels, value):
    if labels:
        rendered = ",".join('%s="%s"' % (k, esc(v)) for k, v in labels.items())
        return "%s{%s} %s" % (name, rendered, value)
    return "%s %s" % (name, value)


def help_block(name, mtype, text):
    return ["# HELP %s %s" % (name, text), "# TYPE %s %s" % (name, mtype)]


def open_db():
    conn = sqlite3.connect("file:%s?mode=ro" % DB_PATH, uri=True, timeout=10)
    conn.execute("PRAGMA query_only = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def collect():
    """Returns (prometheus_text, n_section_errors)."""
    lines = []
    errors = 0
    conn = None
    if os.path.exists(DB_PATH):
        try:
            conn = open_db()
        except sqlite3.Error as exc:
            errors += 1
            log("cannot open db: %s" % exc)
    else:
        errors += 1
        log("db missing: %s" % DB_PATH)

    if conn is not None:
        try:
            # alerts (kind=crowdsec; CAPI/cscli alerts are synthetic).
            # Rows are collected first and emitted after the events index is
            # built, so each alert can carry its target host.
            alert_rows = []
            try:
                rows = conn.execute(
                    "SELECT id, source_ip, source_country, source_as_number,"
                    " source_as_name, scenario, kind, created_at FROM alerts"
                    " WHERE kind = 'crowdsec' AND created_at > datetime('now', ?)"
                    " ORDER BY id DESC LIMIT ?",
                    ("-%s days" % ALERT_WINDOW_DAYS, MAX_ALERT_SERIES)).fetchall()
                for alert_id, ip, country, asn, asn_name, scenario, kind, created in rows:
                    alert_rows.append((alert_id, ip, country, asn, asn_name,
                                       scenario, kind, created))
            except sqlite3.Error as exc:
                errors += 1
                log("alerts query failed: %s" % exc)

            # events (requests parsed by the crowdsec traefik agent)
            ip_host = Counter()
            useragents = Counter()
            ev_index = {}
            try:
                rows = conn.execute(
                    "SELECT created_at, serialized FROM events"
                    " WHERE created_at > datetime('now', ?)"
                    " ORDER BY id DESC LIMIT ?",
                    ("-%s hours" % EVENT_WINDOW_HOURS, MAX_EVENTS_SCAN)).fetchall()
                for (created, serialized) in rows:
                    try:
                        ev = json.loads(serialized)
                    except (ValueError, TypeError):
                        continue
                    if isinstance(ev, list):
                        # crowdsec serializes events as [{"key": ..., "value": ...}]
                        flat = {}
                        for item in ev:
                            if isinstance(item, dict) and "key" in item:
                                flat[str(item["key"])] = item.get("value")
                        ev = flat
                    if not isinstance(ev, dict):
                        continue
                    ip = ev.get("source_ip") or ""
                    if not ip:
                        continue
                    host = ev.get("target_fqdn") or ev.get("traefik_router_name") or "-"
                    ip_host[(ip, host)] += 1
                    ev_index.setdefault(ip, []).append((str(created)[:19], host))
                    ua = ev.get("http_user_agent") or ""
                    if ua:
                        useragents[(ip, ua)] += 1
                lines += help_block("crowdsec_ip_host_events", "gauge",
                                    "Requests per source IP and target host (window: %s hours)." % EVENT_WINDOW_HOURS)
                for (ip, host), n in ip_host.most_common(MAX_IP_HOST_SERIES):
                    lines.append(metric("crowdsec_ip_host_events", {"ip": ip, "target_fqdn": host}, n))
                lines += help_block("crowdsec_recent_useragents", "gauge",
                                    "User agents per source IP (window: %s hours, top %d)."
                                    % (EVENT_WINDOW_HOURS, USERAGENT_TOP_N))
                for (ip, ua), n in useragents.most_common(USERAGENT_TOP_N):
                    lines.append(metric("crowdsec_recent_useragents", {"ip": ip, "user_agent": ua}, n))
            except sqlite3.Error as exc:
                errors += 1
                log("events query failed: %s" % exc)

            # enrich alerts with the target host: most common host seen for the
            # same source IP within +/-1h of the alert timestamp
            try:
                for alert_id, ip, country, asn, asn_name, scenario, kind, created in alert_rows:
                    ts = str(created)[:19] if created else ""
                    target = "-"
                    t0 = None
                    if ts:
                        try:
                            t0 = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
                        except ValueError:
                            t0 = None
                    if t0 is not None and ip:
                        hosts = Counter()
                        for ets, host in ev_index.get(ip, []):
                            try:
                                et = datetime.strptime(ets, "%Y-%m-%d %H:%M:%S")
                            except ValueError:
                                continue
                            if abs((et - t0).total_seconds()) <= 3600:
                                hosts[host] += 1
                        if hosts:
                            target = hosts.most_common(1)[0][0]
                    lines.append(metric("crowdsec_alert_info", {
                        "alert_id": alert_id, "ip": ip or "", "country": country or "",
                        "asn_number": asn or "", "asn_name": asn_name or "",
                        "scenario": scenario or "", "kind": kind or "",
                        "created_at": ts, "target_fqdn": target}, 1))
            except Exception as exc:  # never fail the scrape over enrichment
                errors += 1
                log("alert enrichment failed: %s" % exc)

            # active local decisions (CAPI blocklist excluded: ~15k churn)
            try:
                rows = conn.execute(
                    "SELECT value, origin, scenario, type, until FROM decisions"
                    " WHERE until > datetime('now') AND origin <> 'CAPI'"
                    " ORDER BY id DESC LIMIT ?",
                    (MAX_DECISION_SERIES,)).fetchall()
                lines += help_block("crowdsec_decision_info", "gauge",
                                    "Active non-CAPI decisions (bans/remediations) per IP.")
                for value, origin, scenario, dtype, until in rows:
                    lines.append(metric("crowdsec_decision_info", {
                        "ip": value or "", "origin": origin or "", "scenario": scenario or "",
                        "type": dtype or "", "until": until or ""}, 1))
            except sqlite3.Error as exc:
                errors += 1
                log("decisions query failed: %s" % exc)
        finally:
            conn.close()

    lines += help_block("crowdsec_exporter_info", "gauge", "Exporter build info.")
    lines.append(metric("crowdsec_exporter_info", {"version": VERSION}, 1))
    if errors == 0:
        lines += help_block("crowdsec_exporter_last_success_timestamp", "gauge",
                            "Unix time of the last fully successful scrape.")
        lines.append(metric("crowdsec_exporter_last_success_timestamp", {}, time.time()))
    return "\n".join(lines) + "\n", errors


class Handler(BaseHTTPRequestHandler):
    server_version = "crowdsec-exporter/" + VERSION

    def do_GET(self):
        if self.path in ("/", "/healthz"):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"ok\n")
            return
        if self.path != "/metrics":
            self.send_error(404, "not found")
            return
        started = time.time()
        try:
            body, errors = collect()
        except Exception as exc:  # never crash the scrape endpoint
            log("collect failed: %s" % exc)
            self.send_error(500, "collect failed")
            return
        payload = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        log("scrape ok in %.0fms errors=%d" % ((time.time() - started) * 1000, errors))

    def log_message(self, fmt, *args):
        pass  # silence default access log


def main():
    server = ThreadingHTTPServer((BIND_HOST, BIND_PORT), Handler)
    server.daemon_threads = True
    log("listening on %s:%d db=%s" % (BIND_HOST, BIND_PORT, DB_PATH))
    server.serve_forever()


if __name__ == "__main__":
    main()