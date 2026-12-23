
import asyncio
import json
import re

from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools


load_dotenv()


# --------------------------------------------------
# 1. Airport name normalization
# --------------------------------------------------

AIRPORT_CODES = {
    "lahore": "LHE",
    "lhe": "LHE",
    "dubai": "DXB",
    "dxb": "DXB",
    "dbx": "DXB"
}

# Only these IDs are supported by the local mock database.
MOCK_FLIGHT_IDS = {"FL001", "FL002"}


def normalize_airport_names(text):

    for name, code in AIRPORT_CODES.items():

        text = re.sub(
            rf"\b{re.escape(name)}\b",
            code,
            text,
            flags=re.IGNORECASE
        )

    return text


# --------------------------------------------------
# 2. Helper functions
# --------------------------------------------------

def get_tool_text(result):

    if isinstance(result, str):
        return result

    if isinstance(result, dict):
        return json.dumps(result, indent=2)

    if isinstance(result, list):

        parts = []

        for item in result:

            if isinstance(item, str):
                parts.append(item)

            elif hasattr(item, "text"):
                parts.append(item.text)

            elif isinstance(item, dict) and "text" in item:
                parts.append(item["text"])

        return "\n".join(parts)

    if hasattr(result, "content"):
        return get_tool_text(result.content)

    return str(result)


def parse_tool_json(result):

    if isinstance(result, dict):
        return result

    text = get_tool_text(result)

    try:
        return json.loads(text)

    except (json.JSONDecodeError, TypeError):
        return None


def extract_passenger_details(text):

    details = {}

    # Capture email value even if it is invalid.
    email_match = re.search(
        r"\bemail\s*(?:is|:)\s*([^\s,;]+)",
        text,
        re.IGNORECASE
    )

    if email_match:

        details["passenger_email"] = (
            email_match.group(1).strip(
                " \t\r\n,;.!?"
            )
        )

    # Extract passenger name.
    name_match = re.search(
        r"\b(?:passenger\s+)?name\s+(?:is|:)\s*(.+?)(?=\s*(?:,|;|\band\b)?\s*email\b|$)",
        text,
        re.IGNORECASE
    )

    if name_match:

        name = name_match.group(1).strip(
            " \t\r\n,;.! "
        )

        if name:
            details["passenger_name"] = name

    return details


def is_valid_email(email):

    if not isinstance(email, str):
        return False

    email = email.strip()

    return bool(
        re.fullmatch(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
            email
        )
    )


def is_rejection(text):

    normalized = re.sub(
        r"[^\w\s]",
        "",
        text.lower()
    )

    normalized = " ".join(normalized.split())

    rejection_phrases = [
        "no",
        "no thanks",
        "no thank you",
        "dont book",
        "do not book",
        "dont reserve",
        "do not reserve",
        "cancel it",
        "cancel this",
        "cancel reservation",
        "reject",
        "stop"
    ]

    return normalized in rejection_phrases


def print_tool_result(title, result):

    print(f"\n{title}")
    print("-" * 45)
    print(get_tool_text(result))
    print("-" * 45)


# --------------------------------------------------
# 3. Main function
# --------------------------------------------------

async def main():

    client = MultiServerMCPClient(
        {
            "flight_server": {
                "transport": "stdio",
                "command": "python",
                "args": ["flight_server.py"]
            }
        }
    )

    # Keep MCP session active.
    async with client.session("flight_server") as session:

        tools = await load_mcp_tools(session)

        print("Available MCP tools:")

        for item in tools:
            print("-", item.name)

        # Get original MCP tools.
        search_flights_mcp = next(
            item for item in tools
            if item.name == "search_flights"
        )

        get_flight_details_mcp = next(
            item for item in tools
            if item.name == "get_flight_details"
        )

        reserve_flight_mcp = next(
            item for item in tools
            if item.name == "reserve_flight"
        )

        cancel_reservation_mcp = next(
            item for item in tools
            if item.name == "cancel_reservation"
        )

        # --------------------------------------------------
        # 4. Application state
        # --------------------------------------------------

        pending_reservation = None
        last_successful_reservation = None
        last_cancellation_result = None

        awaiting_post_success_ack = False

        reservation_counter = 0
        conversation_counter = 1

        # Store the latest Ktemia search internally.
        latest_search_token = None
        latest_search_result_ids = set()

        # Passenger details captured independently
        # from the user's original messages.
        captured_passenger_details = {
            "passenger_name": None,
            "passenger_email": None
        }

        def make_config():

            return {
                "configurable": {
                    "thread_id": f"flight-test-{conversation_counter}"
                }
            }

        config = make_config()

        def reset_conversation():

            nonlocal conversation_counter, config

            conversation_counter += 1
            config = make_config()

            print("\n[Conversation history reset]")

        def clear_passenger_details():

            captured_passenger_details["passenger_name"] = None
            captured_passenger_details["passenger_email"] = None

        # --------------------------------------------------
        # 5. Search real flights using Ktemia
        # --------------------------------------------------

        @tool
        async def search_flight_tool(
            origin: str,
            destination: str,
            travel_date: str
        ) -> str:
            """
            Search real flight offers through the Ktemia API.

            Use airport codes such as LHE and DXB.
            Date format must be YYYY-MM-DD.

            Store the returned search token and flight IDs
            internally for the flight details tool.

            These results are for searching only.
            They cannot be reserved through the mock database.
            """

            nonlocal latest_search_token
            nonlocal latest_search_result_ids

            result = await search_flights_mcp.ainvoke(
                {
                    "origin": origin,
                    "destination": destination,
                    "date": travel_date
                }
            )

            parsed = parse_tool_json(result)

            if not isinstance(parsed, dict):
                return get_tool_text(result)

            if parsed.get("error"):
                return json.dumps(parsed, indent=2)

            # Store token internally.
            latest_search_token = parsed.get("search_token")

            # Store IDs belonging to this search.
            latest_search_result_ids = {
                str(flight.get("flight_id"))
                for flight in parsed.get("flights", [])
                if flight.get("flight_id")
            }

            if not latest_search_token:
                latest_search_result_ids = set()

                return (
                    "Ktemia search completed, but no search token "
                    "was returned. Flight details cannot be retrieved."
                )

            # Do not expose the token to the AI.
            display_results = {
                key: value
                for key, value in parsed.items()
                if key != "search_token"
            }

            return json.dumps(display_results, indent=2)

        # --------------------------------------------------
        # 6. Get selected flight details using Ktemia
        # --------------------------------------------------

        @tool
        async def get_flight_details_tool(result_id: str) -> str:
            """
            Retrieve detailed information and seller booking
            options for a selected Ktemia flight.

            Use the exact flight_id returned by the latest
            search_flight_tool result.

            This tool returns seller booking URLs.
            It does not book or reserve a flight.
            """

            if not latest_search_token:

                return (
                    "Flight details unavailable. "
                    "Search for flights first."
                )

            result_id = result_id.strip()

            if result_id not in latest_search_result_ids:

                return (
                    "Invalid flight selection. "
                    "Use a flight ID from the latest Ktemia search."
                )

            result = await get_flight_details_mcp.ainvoke(
                {
                    "search_token": latest_search_token,
                    "result_id": result_id
                }
            )

            return get_tool_text(result)

        # --------------------------------------------------
        # 7. Prepare mock reservation tool
        # --------------------------------------------------

        @tool
        def prepare_reservation(
            flight_id: str,
            passenger_name: str,
            passenger_email: str
        ) -> str:
            """
            Prepare a mock reservation.

            Only FL001 and FL002 are supported.
            This tool does not reserve a seat.

            Passenger details must exactly match the
            details independently captured from the user.
            """

            nonlocal pending_reservation
            nonlocal reservation_counter

            # Validate mock flight ID.
            flight_id = flight_id.strip().upper()

            if flight_id not in MOCK_FLIGHT_IDS:

                return (
                    "Reservation rejected. This flight ID is not "
                    "supported by the local mock reservation system. "
                    "Ktemia search results cannot be reserved here. "
                    "Real booking is not implemented yet."
                )

            # Prevent overwriting an existing request.
            if pending_reservation is not None:

                return (
                    "A reservation is already awaiting confirmation. "
                    "Resolve the existing request first."
                )

            # Verify passenger details against original user input.
            expected_name = captured_passenger_details[
                "passenger_name"
            ]

            expected_email = captured_passenger_details[
                "passenger_email"
            ]

            if not expected_name or not expected_email:

                return (
                    "Reservation rejected. Passenger details have "
                    "not been verified from the user's messages. "
                    "Ask the user to provide passenger name and email."
                )

            if (
                passenger_name.strip().casefold()
                != expected_name.casefold()
                or
                passenger_email.strip().casefold()
                != expected_email.casefold()
            ):

                return (
                    "RESERVATION REJECTED: The passenger details "
                    "supplied to this tool do not match the details "
                    "provided by the user. Do not retry with invented "
                    "details. Ask the user to provide their passenger "
                    "name and email again."
                )

            # Always use independently captured details.
            passenger_name = expected_name
            passenger_email = expected_email

            # Validate email before preparing reservation.
            if not is_valid_email(passenger_email):

                return (
                    "INVALID EMAIL ADDRESS: The email address "
                    "provided is not valid. Please ask the user "
                    "to enter a valid email address. "
                    "Do not prepare the reservation yet."
                )

            reservation_counter += 1

            confirmation_code = (
                f"CONFIRM-{reservation_counter:03d}"
            )

            details = {
                "flight_id": flight_id,
                "passenger_name": passenger_name,
                "passenger_email": passenger_email
            }

            pending_reservation = {
                "details": details,
                "confirmation_code": confirmation_code
            }

            return (
                "Mock reservation details prepared successfully.\n"
                "IMPORTANT: No seat has been reserved yet.\n\n"
                f"Mock Flight ID: {flight_id}\n"
                f"Passenger: {passenger_name}\n"
                f"Email: {passenger_email}\n\n"
                f"Confirmation code: {confirmation_code}\n\n"
                "Ask the user to enter this exact code. "
                "Do not claim the reservation is completed."
            )

        # --------------------------------------------------
        # 8. Cancellation tool
        # --------------------------------------------------

        @tool
        async def cancel_reservation_tool(
            reservation_id: str
        ) -> str:
            """
            Cancel an existing mock reservation.

            Only use this when the user explicitly requests
            cancellation and provides the reservation ID.
            """

            nonlocal last_cancellation_result

            result = await cancel_reservation_mcp.ainvoke(
                {
                    "reservation_id": reservation_id
                }
            )

            last_cancellation_result = result

            return get_tool_text(result)

        # --------------------------------------------------
        # 9. AI agent instructions
        # --------------------------------------------------

        # Use Pakistan Standard Time instead of the
        # Ubuntu machine's default time zone.
        today = datetime.now(
            ZoneInfo("Asia/Karachi")
        ).date()

        system_prompt = f"""
You are a flight search and reservation assistant.

Today's date is {today}.

IMPORTANT SYSTEM SEPARATION:

This application has two separate flight systems:

1. REAL FLIGHT SEARCH THROUGH KTEMIA:

- search_flight_tool uses the Ktemia API.
- It returns real flight search offers.
- Flight IDs may be long hexadecimal strings.
- Prices and availability can change.
- Searching does not book or hold a seat.

2. LOCAL MOCK RESERVATION SYSTEM:

- prepare_reservation and the reservation confirmation
  process use our local SQLite database.
- This system supports only mock flight IDs such as
  FL001 and FL002.
- It does not support Ktemia flight IDs.
- It is only for testing and demonstration.

FLIGHT SEARCH:

1. Ask for origin, destination and travel date if missing.
2. Use three-letter airport codes.
3. Use YYYY-MM-DD date format.
4. Convert relative dates such as today, tomorrow and next Monday
   into the correct date.
5. Use search_flight_tool to search flights.
6. Never invent flight details, prices or available seats.
7. Show returned flight options clearly.
8. Include the exact flight_id when showing each option.
9. Explain that prices and offers may change.
10. Never describe search results as booked or reserved.

FLIGHT DETAILS AND SELLER OPTIONS:

1. When the user selects a Ktemia flight, use
   get_flight_details_tool.
2. Pass the exact flight_id from the latest search.
3. Do not ask the user for a search token.
4. The application manages the search token internally.
5. Show the returned flight details and booking options.
6. Show seller name and returned price.
7. Provide the exact booking_url returned by Ktemia.
8. Never modify or invent a booking URL.
9. Explain that the URL takes the user to the seller's website.
10. Ktemia does not complete the booking or hold a seat.
11. Never claim that a flight is booked after retrieving details.
12. If the selected ID is not from the latest search,
    ask the user to search again or select a valid result.

RESERVATION:

1. The local mock reservation system supports only FL001 and FL002.
2. Never pass a Ktemia flight ID to prepare_reservation.
3. Never claim that a Ktemia flight has been reserved.
4. If a user selects a Ktemia result and requests booking,
   explain that real booking is not implemented yet.
5. Mock reservations may be prepared only for supported
   mock flight IDs.
6. Collect passenger name and email.
7. Python independently captures passenger details from
   the user's original messages.
8. Never invent, modify or substitute passenger names or emails.
9. The prepare_reservation tool verifies its arguments against
   the independently captured passenger details.
10. If the tool rejects passenger details, ask the user to
    provide them again. Never guess or substitute details.
11. If an email address is invalid, ask the user to provide
    a valid email address.
12. Use prepare_reservation only after collecting all details.
13. Explain that preparation does not reserve a seat.
14. Require the exact confirmation code.
15. Never treat ordinary words such as yes or okay as confirmation.
16. Never claim a reservation is successful unless the
    application confirms that it is reserved.

CANCELLATION:

1. Ask for the reservation ID if missing.
2. Use cancel_reservation_tool only when the user explicitly
   requests cancellation of an existing mock reservation.
3. Never cancel a reservation just because the user says no.
4. Report the actual tool result.

GENERAL:

- Never invent information.
- Keep answers simple and clear.
- Ask questions when information is missing.
- Never claim an action succeeded without its actual result.
"""

        agent_tools = [
            search_flight_tool,
            get_flight_details_tool,
            prepare_reservation,
            cancel_reservation_tool
        ]

        agent = create_agent(
            model="google_genai:gemini-3.5-flash-lite",
            tools=agent_tools,
            system_prompt=system_prompt,
            checkpointer=InMemorySaver()
        )

        print("\nAI-accessible tools:")

        for item in agent_tools:
            print("-", item.name)

        print("\nFlight Reservation Agent is ready.")
        print("Type 'exit' to stop.")

        # --------------------------------------------------
        # 10. Conversation loop
        # --------------------------------------------------

        while True:

            user_input = input("\nYou: ").strip()

            if not user_input:
                continue

            if user_input.lower() in ["exit", "quit"]:
                print("Goodbye!")
                break

            # ----------------------------------------------
            # A. Handle pending reservation
            # ----------------------------------------------

            if pending_reservation is not None:

                expected_code = pending_reservation[
                    "confirmation_code"
                ]

                # Exact confirmation code.
                if user_input.upper() == expected_code:

                    details = pending_reservation["details"]

                    print("\nConfirming mock reservation...")

                    try:

                        # Final safety check before calling MCP.
                        if details["flight_id"] not in MOCK_FLIGHT_IDS:

                            pending_reservation = None
                            clear_passenger_details()
                            reset_conversation()

                            print(
                                "\nReservation rejected. "
                                "Only supported mock flight IDs "
                                "can be reserved."
                            )

                            continue

                        result = await reserve_flight_mcp.ainvoke(
                            details
                        )

                        parsed = parse_tool_json(result)

                        reservation = None

                        if isinstance(parsed, dict):
                            reservation = parsed.get("reservation")

                        # Check actual server response.
                        if (
                            isinstance(reservation, dict)
                            and reservation.get("status") == "reserved"
                        ):

                            last_successful_reservation = parsed

                            pending_reservation = None
                            clear_passenger_details()

                            awaiting_post_success_ack = True

                            reset_conversation()

                            print_tool_result(
                                "MOCK RESERVATION SUCCESSFUL",
                                result
                            )

                            print(
                                "\nYour mock seat has been reserved "
                                "successfully."
                            )

                        else:

                            # Server returned an error.
                            pending_reservation = None
                            clear_passenger_details()

                            reset_conversation()

                            print_tool_result(
                                "MOCK RESERVATION FAILED",
                                result
                            )

                            print(
                                "\nThe mock reservation was not completed. "
                                "You can search and try again."
                            )

                    except Exception as error:

                        print("\nReservation error:", error)

                        print(
                            "The confirmation request is still pending. "
                            "You can retry the confirmation code."
                        )

                    continue

                # Explicit rejection.
                if is_rejection(user_input):

                    pending_reservation = None
                    clear_passenger_details()

                    reset_conversation()

                    print(
                        "\nPending mock reservation rejected. "
                        "No seat was reserved."
                    )

                    continue

                # Wrong confirmation code.
                if user_input.upper().startswith("CONFIRM-"):

                    print(
                        "\nIncorrect confirmation code. "
                        "Please enter the exact code shown above."
                    )

                    continue

                # Ordinary yes or other message.
                print(
                    "\nA mock reservation is awaiting confirmation."
                    "\nEnter the exact confirmation code to reserve "
                    "the seat, or type 'no' to reject it."
                )

                continue

            # ----------------------------------------------
            # B. Handle immediate response after booking
            # ----------------------------------------------

            if awaiting_post_success_ack:

                awaiting_post_success_ack = False

                if is_rejection(user_input):

                    print(
                        "\nYour mock reservation is already confirmed. "
                        "Typing 'no' does not cancel it."
                    )

                    print(
                        "To cancel it, explicitly request cancellation "
                        "and provide your reservation ID."
                    )

                    continue

            # ----------------------------------------------
            # C. Capture passenger details from original input
            # ----------------------------------------------

            extracted_details = extract_passenger_details(
                user_input
            )

            if "passenger_name" in extracted_details:

                captured_passenger_details["passenger_name"] = (
                    extracted_details["passenger_name"]
                )

            if "passenger_email" in extracted_details:

                captured_passenger_details["passenger_email"] = (
                    extracted_details["passenger_email"]
                )

            # ----------------------------------------------
            # D. Normalize airport names
            # ----------------------------------------------

            normalized_input = normalize_airport_names(
                user_input
            )

            # ----------------------------------------------
            # E. Process with AI
            # ----------------------------------------------

            last_cancellation_result = None

            try:

                response = await agent.ainvoke(
                    {
                        "messages": [
                            {
                                "role": "user",
                                "content": normalized_input
                            }
                        ]
                    },
                    config=config
                )

                # Display actual cancellation result.
                if last_cancellation_result is not None:

                    print_tool_result(
                        "MOCK CANCELLATION RESULT",
                        last_cancellation_result
                    )

                    clear_passenger_details()
                    reset_conversation()

                    continue

                # Display AI response.
                messages = response.get("messages", [])

                if messages:

                    content = messages[-1].content

                    print(
                        "\nAssistant:",
                        get_tool_text(content)
                    )

            except Exception as error:

                print("\nAgent error:", error)


if __name__ == "__main__":
    asyncio.run(main())
