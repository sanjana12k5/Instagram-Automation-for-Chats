#!/usr/bin/env python3
"""
Helper script to apply and obtain an API key from PseudoGram Mock API.
"""
import sys
import argparse
import httpx

MOCK_API_BASE_URL = "https://pseudogram-api.onrender.com"


def apply_and_keygen(name: str, email: str, phone: str, linkedin_url: str, whatsapp: str = None):
    client = httpx.Client(timeout=30.0)

    apply_payload = {
        "name": name,
        "email": email,
        "phone": phone,
        "linkedin_url": linkedin_url
    }
    if whatsapp:
        apply_payload["whatsapp"] = whatsapp

    print(f"▶ Step 1: Applying for API Key via POST {MOCK_API_BASE_URL}/v1/apply ...")
    try:
        res = client.post(f"{MOCK_API_BASE_URL}/v1/apply", json=apply_payload)
        print(f"Apply response ({res.status_code}): {res.text}")
    except Exception as e:
        print(f"❌ Apply request error: {e}")
        return

    print(f"\n▶ Step 2: Fetching API Key via POST {MOCK_API_BASE_URL}/v1/keygen ...")
    try:
        res = client.post(f"{MOCK_API_BASE_URL}/v1/keygen", json={"email": email})
        if res.status_code == 200:
            data = res.json()
            api_key = data.get("api_key")
            print("\n" + "=" * 55)
            print(f"🎉 SUCCESS! Your API Key: {api_key}")
            print(f"Associated Email: {data.get('email')}")
            print("=" * 55)
            print("\nSet this API Key in your environment / docker-compose.yml / .env:")
            print(f"API_KEY={api_key}")
            print(f"WEBHOOK_SECRET={api_key}\n")
        else:
            print(f"❌ Keygen failed ({res.status_code}): {res.text}")
    except Exception as e:
        print(f"❌ Keygen request error: {e}")


def main():
    parser = argparse.ArgumentParser(description="Apply & Generate API Key for LinkPlease")
    parser.add_argument("--name", required=True, help="Your full name")
    parser.add_argument("--email", required=True, help="Your email address")
    parser.add_argument("--phone", required=True, help="Your phone number (e.g. +919876543210)")
    parser.add_argument("--linkedin", required=True, help="Your LinkedIn profile URL")
    parser.add_argument("--whatsapp", help="Your WhatsApp number (optional if same as phone)")

    args = parser.parse_args()
    apply_and_keygen(args.name, args.email, args.phone, args.linkedin, args.whatsapp)


if __name__ == "__main__":
    main()
