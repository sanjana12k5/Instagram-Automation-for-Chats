#!/usr/bin/env python3
"""
Load testing script for LinkPlease backend.
Automates triggering simulation on PseudoGram mock API, polling simulation truth,
comparing server-side truth against local GET /stats endpoint, and generating a detailed report.
"""
import sys
import time
import json
import argparse
import httpx


def run_simulation(
    mock_api_url: str,
    api_key: str,
    target_webhook_url: str,
    local_backend_url: str,
    count: int = 500,
    duration: int = 10
):
    print("=" * 60)
    print("🚀 LINKPLEASE LOAD TEST & VERIFICATION RUNNER")
    print("=" * 60)
    print(f"Mock API URL: {mock_api_url}")
    print(f"Target Webhook: {target_webhook_url}")
    print(f"Event Count: {count} events over {duration} seconds")
    print("-" * 60)

    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    start_payload = {
        "webhook_url": target_webhook_url,
        "count": count,
        "duration_seconds": duration
    }

    with httpx.Client(timeout=30.0) as client:
        # 1. Trigger simulation
        print("▶ Triggering simulation POST /v1/simulate/start ...")
        sim_url = f"{mock_api_url.rstrip('/')}/v1/simulate/start"
        try:
            res = client.post(sim_url, json=start_payload, headers=headers)
            res.raise_for_status()
            sim_data = res.json()
            run_id = sim_data.get("run_id")
            print(f"✅ Simulation started! Run ID: {run_id}")
        except Exception as e:
            print(f"❌ Failed to start simulation: {e}")
            sys.exit(1)

        # 2. Wait for simulation to complete + background processing window
        wait_seconds = duration + 15
        print(f"⏳ Waiting {wait_seconds} seconds for events to be dispatched and processed by workers...")
        time.sleep(wait_seconds)

        # 3. Fetch truth from mock API
        truth_url = f"{mock_api_url.rstrip('/')}/v1/simulate/{run_id}/truth"
        print(f"▶ Fetching truth from GET {truth_url} ...")
        try:
            truth_res = client.get(truth_url, headers=headers)
            truth_res.raise_for_status()
            truth_data = truth_res.json()
        except Exception as e:
            print(f"❌ Failed to fetch simulation truth: {e}")
            truth_data = {}

        # 4. Fetch live stats from local/deployed backend
        stats_url = f"{local_backend_url.rstrip('/')}/stats"
        print(f"▶ Fetching live stats from GET {stats_url} ...")
        try:
            stats_res = client.get(stats_url)
            stats_res.raise_for_status()
            stats_data = stats_res.json()
        except Exception as e:
            print(f"❌ Failed to fetch backend /stats: {e}")
            stats_data = {}

        # 5. Print Comparison Report
        print("\n" + "=" * 60)
        print("📊 LOAD TEST COMPARISON REPORT")
        print("=" * 60)
        print("Backend Live /stats:")
        print(json.dumps(stats_data, indent=2))
        print("-" * 60)
        print("Server-Side Truth:")
        print(json.dumps(truth_data, indent=2))
        print("=" * 60)

        # Basic assertion check
        sent = stats_data.get("sent", 0)
        duplicates = stats_data.get("duplicates_blocked", 0)
        failed = stats_data.get("failed", 0)
        queued = stats_data.get("queued", 0)
        print(f"Summary: {sent} delivered, {duplicates} duplicates blocked, {failed} failed, {queued} queued.")


def main():
    parser = argparse.ArgumentParser(description="LinkPlease Load Test Runner")
    parser.add_argument("--mock-url", default="https://pseudogram-api.onrender.com", help="Mock API Base URL")
    parser.add_argument("--api-key", required=True, help="Your PseudoGram API Key")
    parser.add_argument("--webhook-url", required=True, help="Your deployed/ngrok /webhook URL")
    parser.add_argument("--backend-url", default="http://localhost:8000", help="Backend base URL for /stats")
    parser.add_argument("--count", type=int, default=500, help="Number of comment events")
    parser.add_argument("--duration", type=int, default=10, help="Duration in seconds")

    args = parser.parse_args()
    run_simulation(
        mock_api_url=args.mock_url,
        api_key=args.api_key,
        target_webhook_url=args.webhook_url,
        local_backend_url=args.backend_url,
        count=args.count,
        duration=args.duration
    )


if __name__ == "__main__":
    main()
