
import sqlite3
import os
import re
import requests

from datetime import date, datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP


# --------------------------------------------------
# 1. Configuration
# --------------------------------------------------

load_dotenv()

KTEMIA_API_KEY = os.getenv("KTEMIA_API_KEY")
KTEMIA_BASE_URL = "https://api.ktemia.com"

API_TIMEOUT = 30
MAX_FLIGHT_RESULTS = 10

mcp = FastMCP("Flight Server")

# Store database beside this Python file.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "flight_reservations.db")


# --------------------------------------------------
# 2. Database connection
# --------------------------------------------------

def get_connection():

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    return conn


# --------------------------------------------------
# 3. Initialize database
# --------------------------------------------------

def initialize_database():

    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS flights (
                flight_id TEXT PRIMARY KEY,
                airline TEXT NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                date TEXT NOT NULL,
                departure TEXT NOT NULL,
                arrival TEXT NOT NULL,
                price REAL NOT NULL,
                available_seats INTEGER NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                flight_id TEXT NOT NULL,
                passenger_name TEXT NOT NULL,
                passenger_email TEXT NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY (flight_id)
                    REFERENCES flights(flight_id)
            )
        """)

        # Prevent duplicate active reservations.
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            unique_active_reservation
            ON reservations(flight_id, passenger_email)
            WHERE status = 'reserved'
        """)

        # Insert mock flights only if they do not exist.
        initial_flights = [
            (
                "FL001", "PIA", "LHE", "DXB",
                "2026-10-20", "08:00", "11:30",
                250, 2
            ),
            (
                "FL002", "Emirates", "LHE", "DXB",
                "2026-10-20", "14:00", "17:30",
                450, 2
            )
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO flights (
                flight_id,
                airline,
                origin,
                destination,
                date,
                departure,
                arrival,
                price,
                available_seats
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, initial_flights)


# --------------------------------------------------
# 4. Common validation and API helpers
# --------------------------------------------------

def validate_airport_code(code):

    if not isinstance(code, str):
        return False

    return bool(re.fullmatch(r"[A-Za-z]{3}", code.strip()))


def validate_travel_date(travel_date):

    if not isinstance(travel_date, str):
        return False

    try:
        parsed_date = date.fromisoformat(travel_date)

        # Require YYYY-MM-DD format.
        if parsed_date.isoformat() != travel_date:
            return False

        # Use Pakistan Standard Time for date validation.
        today = datetime.now(
            ZoneInfo("Asia/Karachi")
        ).date()

        if parsed_date < today:
            return False

        return True

    except ValueError:
        return False


def get_api_error_message(response):

    status_code = response.status_code

    if status_code == 401:
        return "Ktemia API authentication failed. Check your API key."

    if status_code == 403:
        return "Ktemia access denied. Check your API plan and permissions."

    if status_code == 404:
        return "The requested Ktemia resource was not found. The search token or flight ID may be invalid or expired."

    if status_code == 429:
        return "Ktemia API rate limit reached. Please wait before trying again."

    if status_code >= 500:
        return "Ktemia server is temporarily unavailable. Please try again later."

    try:
        error_data = response.json()

        if isinstance(error_data, dict):
            message = (
                error_data.get("message")
                or error_data.get("error")
                or error_data.get("detail")
            )

            if message:
                return f"Ktemia API error: {message}"

    except (ValueError, TypeError):
        pass

    return f"Ktemia API returned HTTP status {status_code}."


def make_api_request(method, endpoint, **kwargs):
    """Make a Ktemia request with consistent error handling."""

    try:

        response = requests.request(
            method,
            f"{KTEMIA_BASE_URL}{endpoint}",
            timeout=API_TIMEOUT,
            **kwargs
        )

        if not response.ok:
            return None, get_api_error_message(response)

        try:
            data = response.json()

        except ValueError:
            return None, "Ktemia returned an invalid JSON response."

        if not isinstance(data, dict):
            return None, "Ktemia returned an unexpected response format."

        return data, None

    except requests.Timeout:
        return None, "Ktemia request timed out. Please try again."

    except requests.ConnectionError:
        return None, "Could not connect to Ktemia. Check your internet connection."

    except requests.RequestException:
        return None, "An unexpected network error occurred while contacting Ktemia."


def get_api_headers():

    if not KTEMIA_API_KEY:
        return None

    return {
        "X-API-Key": KTEMIA_API_KEY,
        "Content-Type": "application/json"
    }


# --------------------------------------------------
# 5. Search real flights using Ktemia
# --------------------------------------------------

def search_ktemia_flights(origin: str, destination: str, date: str):
    """Search real flight offers using Ktemia."""

    # Check API key.
    headers = get_api_headers()

    if not headers:
        return {"error": "Ktemia API key is missing. Check your .env file."}

    # Validate origin.
    if not validate_airport_code(origin):
        return {
            "error": "Invalid origin airport code. Use a valid three-letter IATA code."
        }

    # Validate destination.
    if not validate_airport_code(destination):
        return {
            "error": "Invalid destination airport code. Use a valid three-letter IATA code."
        }

    origin = origin.strip().upper()
    destination = destination.strip().upper()

    if origin == destination:
        return {
            "error": "Origin and destination airports must be different."
        }

    # Validate travel date.
    if not validate_travel_date(date):
        return {
            "error": "Invalid travel date. Enter a valid future date in YYYY-MM-DD format."
        }

    search_data = {
        "origin": origin,
        "destination": destination,
        "departureDate": date,
        "cabin": "economy",
        "passengers": {
            "adults": 1,
            "children": 0,
            "infantsOnLap": 0
        },
        "sortBy": "price",
        "sortOrder": "asc"
    }

    # Step 1: Start flight search.
    search_result, error = make_api_request(
        "POST",
        "/flights/search",
        headers=headers,
        json=search_data
    )

    if error:
        return {"error": error}

    search_token = search_result.get("searchToken")

    if not search_token:
        return {
            "error": "Ktemia did not return a search token."
        }

    # Step 2: Retrieve search results.
    results_data, error = make_api_request(
        "GET",
        "/flights/results",
        headers=headers,
        params={"token": search_token}
    )

    if error:
        return {"error": error}

    flights = results_data.get("flights", [])

    if not isinstance(flights, list):
        return {
            "error": "Ktemia returned an invalid flight results format."
        }

    if not flights:
        return {
            "source": "Ktemia",
            "origin": origin,
            "destination": destination,
            "date": date,
            "total_results": 0,
            "flights": [],
            "message": "No flights were found for this route and date."
        }

    formatted_flights = []

    # Process first 10 results.
    for flight in flights[:MAX_FLIGHT_RESULTS]:

        if not isinstance(flight, dict):
            continue

        legs = flight.get("legs", [])
        booking_options = flight.get("bookingOptions", [])

        if not isinstance(legs, list) or not legs:
            continue

        if not isinstance(booking_options, list):
            booking_options = []

        try:
            total_duration = sum(
                int(leg.get("duration") or 0)
                for leg in legs
                if isinstance(leg, dict)
            )

            total_stops = sum(
                int(leg.get("stops") or 0)
                for leg in legs
                if isinstance(leg, dict)
            )

        except (ValueError, TypeError):
            total_duration = None
            total_stops = None

        # Get airline from first segment.
        first_segments = legs[0].get("segments", [])

        airline = None

        if isinstance(first_segments, list) and first_segments:
            if isinstance(first_segments[0], dict):
                airline = first_segments[0].get("airline")

        # Find lowest valid booking option.
        valid_options = []

        for option in booking_options:

            if not isinstance(option, dict):
                continue

            try:
                price = float(option.get("price"))

                if price >= 0:
                    valid_options.append((price, option))

            except (ValueError, TypeError):
                continue

        lowest_price = None

        if valid_options:
            lowest_price = min(
                valid_options,
                key=lambda item: item[0]
            )[1]

        formatted_flights.append({
            "flight_id": flight.get("id"),
            "airline": airline,
            "departure": legs[0].get("departure"),
            "arrival": legs[-1].get("arrival"),
            "duration_minutes": total_duration,
            "stops": total_stops,
            "price": (
                lowest_price.get("price")
                if lowest_price else None
            ),
            "currency": (
                lowest_price.get("currency")
                if lowest_price else None
            ),
            "booking_provider": (
                lowest_price.get("providerCode")
                if lowest_price else None
            )
        })

    if not formatted_flights:
        return {
            "error": "Ktemia returned flight data, but no valid flight results could be processed."
        }

    return {
        "source": "Ktemia",
        "search_token": search_token,
        "origin": origin,
        "destination": destination,
        "date": date,
        "total_results": results_data.get("totalResults", len(flights)),
        "flights": formatted_flights
    }


# --------------------------------------------------
# 6. Get real flight details using Ktemia
# --------------------------------------------------

def get_ktemia_flight_details(search_token: str, result_id: str):
    """Retrieve flight details and seller booking options."""

    headers = get_api_headers()

    if not headers:
        return {"error": "Ktemia API key is missing. Check your .env file."}

    if not isinstance(search_token, str) or not search_token.strip():
        return {"error": "A valid search token is required."}

    if not isinstance(result_id, str) or not result_id.strip():
        return {"error": "A valid flight result ID is required."}

    search_token = search_token.strip()
    result_id = result_id.strip()

    details_data, error = make_api_request(
        "GET",
        "/flights/details",
        headers=headers,
        params={
            "token": search_token,
            "resultId": result_id
        }
    )

    if error:
        return {"error": error}

    if not details_data.get("resultId"):
        return {
            "error": "Ktemia did not return valid flight details. Check the search token and flight ID."
        }

    booking_options = details_data.get("bookingOptions", [])

    if not isinstance(booking_options, list):
        booking_options = []

    formatted_options = []

    for option in booking_options:

        if not isinstance(option, dict):
            continue

        formatted_options.append({
            "provider": option.get("providerCode"),
            "provider_domain": option.get("providerDomain"),
            "price": option.get("price"),
            "currency": option.get("currency"),
            "formatted_price": option.get("formattedPrice"),
            "total_price": option.get("totalPrice"),
            "booking_url": option.get("providerUrl"),
            "bag_fees": option.get("bagFees"),
            "badges": option.get("badges")
        })

    return {
        "source": "Ktemia",
        "result_id": details_data.get("resultId"),
        "trip_info": details_data.get("tripInfo"),
        "legs": details_data.get("legs"),
        "booking_options": formatted_options,
        "message": (
            "No seller booking options were returned."
            if not formatted_options else None
        )
    }


# --------------------------------------------------
# 7. MCP search tool
# --------------------------------------------------

@mcp.tool()
def search_flights(origin: str, destination: str, date: str):
    """Search real flight offers by route and date using Ktemia."""

    return search_ktemia_flights(origin, destination, date)


# --------------------------------------------------
# 7.1 MCP flight details tool
# --------------------------------------------------

@mcp.tool()
def get_flight_details(search_token: str, result_id: str):
    """Get detailed information and seller booking links for a selected Ktemia flight."""

    return get_ktemia_flight_details(search_token, result_id)


# --------------------------------------------------
# 8. Reserve mock flight
# --------------------------------------------------

@mcp.tool()
def reserve_flight(
    flight_id: str,
    passenger_name: str,
    passenger_email: str
):
    """Reserve a mock flight stored in the SQLite database."""

    # Validate input types.
    if not all(
        isinstance(value, str)
        for value in (flight_id, passenger_name, passenger_email)
    ):
        return {"error": "Flight ID, passenger name and email must be text."}

    flight_id = flight_id.strip().upper()
    passenger_name = passenger_name.strip()
    passenger_email = passenger_email.strip().lower()

    if not flight_id:
        return {"error": "Flight ID is required."}

    if not passenger_name:
        return {"error": "Passenger name is required."}

    # Basic email validation.
    if not re.fullmatch(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        passenger_email
    ):
        return {"error": "Invalid email address."}

    try:

        with get_connection() as conn:

            conn.execute("BEGIN IMMEDIATE")

            flight = conn.execute("""
                SELECT *
                FROM flights
                WHERE flight_id = ?
            """, (flight_id,)).fetchone()

            if flight is None:
                return {"error": "Invalid mock flight ID."}

            existing = conn.execute("""
                SELECT *
                FROM reservations
                WHERE flight_id = ?
                AND passenger_email = ?
                AND status = 'reserved'
            """, (flight_id, passenger_email)).fetchone()

            if existing:
                return {
                    "error": "This passenger already has an active reservation for this flight."
                }

            if flight["available_seats"] <= 0:
                return {
                    "error": "No seats available on this flight."
                }

            cursor = conn.execute("""
                INSERT INTO reservations (
                    flight_id,
                    passenger_name,
                    passenger_email,
                    status
                )
                VALUES (?, ?, ?, 'reserved')
            """, (
                flight_id,
                passenger_name,
                passenger_email
            ))

            reservation_id = "RES" + str(cursor.lastrowid)

            conn.execute("""
                UPDATE flights
                SET available_seats = available_seats - 1
                WHERE flight_id = ?
            """, (flight_id,))

            updated_flight = conn.execute("""
                SELECT available_seats
                FROM flights
                WHERE flight_id = ?
            """, (flight_id,)).fetchone()

            return {
                "reservation": {
                    "reservation_id": reservation_id,
                    "flight_id": flight_id,
                    "passenger_name": passenger_name,
                    "passenger_email": passenger_email,
                    "status": "reserved"
                },
                "available_seats": updated_flight["available_seats"]
            }

    except sqlite3.IntegrityError:
        return {
            "error": "This passenger already has an active reservation for this flight."
        }

    except sqlite3.Error:
        return {
            "error": "A database error occurred while creating the reservation."
        }


# --------------------------------------------------
# 9. Cancel mock reservation
# --------------------------------------------------

@mcp.tool()
def cancel_reservation(reservation_id: str):
    """Cancel a mock reservation and restore its seat."""

    if not isinstance(reservation_id, str):
        return {"error": "Reservation ID must be text."}

    reservation_id = reservation_id.strip().upper()

    if not re.fullmatch(r"RES[1-9][0-9]*", reservation_id):
        return {"error": "Invalid reservation ID."}

    reservation_number = int(reservation_id[3:])

    try:

        with get_connection() as conn:

            conn.execute("BEGIN IMMEDIATE")

            reservation = conn.execute("""
                SELECT *
                FROM reservations
                WHERE id = ?
            """, (reservation_number,)).fetchone()

            if reservation is None:
                return {"error": "Reservation not found."}

            if reservation["status"] == "cancelled":
                return {"error": "Reservation is already cancelled."}

            flight = conn.execute("""
                SELECT *
                FROM flights
                WHERE flight_id = ?
            """, (reservation["flight_id"],)).fetchone()

            if flight is None:
                return {"error": "Associated flight not found."}

            conn.execute("""
                UPDATE reservations
                SET status = 'cancelled'
                WHERE id = ?
            """, (reservation_number,))

            conn.execute("""
                UPDATE flights
                SET available_seats = available_seats + 1
                WHERE flight_id = ?
            """, (reservation["flight_id"],))

            updated_flight = conn.execute("""
                SELECT available_seats
                FROM flights
                WHERE flight_id = ?
            """, (reservation["flight_id"],)).fetchone()

            return {
                "reservation": {
                    "reservation_id": reservation_id,
                    "flight_id": reservation["flight_id"],
                    "passenger_name": reservation["passenger_name"],
                    "passenger_email": reservation["passenger_email"],
                    "status": "cancelled"
                },
                "available_seats": updated_flight["available_seats"]
            }

    except sqlite3.Error:
        return {
            "error": "A database error occurred while cancelling the reservation."
        }


# --------------------------------------------------
# 10. Start MCP server
# --------------------------------------------------

if __name__ == "__main__":

    initialize_database()

    print("Flight database initialized.")

    mcp.run()
