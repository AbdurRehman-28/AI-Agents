
import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("KTEMIA_API_KEY")
BASE_URL = "https://api.ktemia.com"

headers = {
    "X-API-Key": API_KEY,
    "Content-Type": "application/json"
}

search_data = {
    "origin": "LHE",
    "destination": "DXB",
    "departureDate": "2026-12-23",
    "cabin": "economy",
    "passengers": {
        "adults": 1,
        "children": 0,
        "infantsOnLap": 0
    },
    "sortBy": "price",
    "sortOrder": "asc"
}

print("Starting flight search...")

response = requests.post(
    f"{BASE_URL}/flights/search",
    headers=headers,
    json=search_data
)

print("Search status:", response.status_code)

data = response.json()

if response.status_code != 200:
    print("Search error:", data)
    exit()

search_token = data.get("searchToken")

if not search_token:
    print("No search token returned:", data)
    exit()

print("Search started successfully!")

results_response = requests.get(
    f"{BASE_URL}/flights/results",
    headers=headers,
    params={"token": search_token}
)

print("Results status:", results_response.status_code)
print(results_response.json())
