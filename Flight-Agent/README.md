# AI Flight Search and Reservation Agent

An AI-powered flight assistant built using **LangChain, Model Context Protocol (MCP), Python, SQLite, and the Ktemia Flight API**.

The agent understands natural-language flight requests, searches flight offers, retrieves flight details, and provides seller booking options. It also includes a separate mock reservation system for demonstrating reservation and cancellation workflows.

## Features

### 1. AI Flight Search
- Understands natural-language flight search requests.
- Supports airport names and IATA codes.
- Converts relative dates such as "tomorrow" into calendar dates.
- Searches real flight offers using the Ktemia API.
- Displays flight information, prices, airlines, and stops.

### 2. Flight Details
- Retrieves additional information about selected flights.
- Displays available seller or booking options.
- Provides booking URLs so users can continue on the seller's website.

### 3. Mock Reservation System
- Uses SQLite for local reservation storage.
- Supports mock flights FL001 and FL002.
- Validates passenger names and email addresses.
- Requires an exact confirmation code before creating a reservation.
- Prevents duplicate active reservations.
- Supports reservation cancellation.
- Restores available seats after cancellation.
- Maintains reservation records after application restarts.

### 4. MCP Integration
- Uses a custom MCP server to expose flight-related tools.
- Connects the MCP server with LangChain.
- Allows the AI agent to call tools based on user requests.

## Technology Stack

- Python
- LangChain
- LangGraph
- Model Context Protocol (MCP)
- Google Gemini
- Ktemia Flight API
- SQLite
- Requests
- Python-dotenv

## Project Structure

```text
flight-agent/
│
├── agent.py
├── flight_server.py
├── client.py
├── test_ktemia.py
├── requirements.txt
├── README.md
├── flightagent_NOTES
├── .env
├── .gitignore
└── flight_reservations.db
```

## Installation

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd flight-agent
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project directory:

```env
GOOGLE_API_KEY=your_google_api_key
KTEMIA_API_KEY=your_ktemia_api_key
```

Never upload API keys or other secrets to GitHub.

### 5. Run the application

```bash
python agent.py
```

## Example Requests

Users can interact with the agent using natural language.

```text
Search flights from Lahore to Dubai tomorrow.
```

```text
Find flights from LHE to DXB on 2026-12-24.
```

```text
Show details for the first flight.
```

```text
I want to reserve mock flight FL001.
```

```text
Cancel reservation RES7.
```

## Architecture

```text
                 User
                   |
                   v
             LangChain Agent
                   |
                   v
                MCP Client
                   |
                   v
              MCP Server
                   |
          +--------+--------+
          |                 |
          v                 v
     Ktemia API         SQLite
          |                 |
          v                 v
    Real Flight Search   Mock Reservations
    Flight Details       Reserve / Cancel
    Seller Booking URLs
```

## Important Limitations

- Ktemia is used for flight search and flight-detail retrieval.
- The application does not directly book real flights.
- It does not hold real seats, issue tickets, or process payments.
- Users must continue through the seller's booking website to complete an actual booking.
- The SQLite reservation system is for mock demonstrations only.
- Flight prices and offers may change.
- API access is subject to Ktemia account limits and availability.

## Security

- API keys are stored in environment variables.
- Passenger email addresses are validated.
- Mock reservations require explicit confirmation.
- Real flight IDs cannot be used in the mock reservation system.

## Project Status

The Python CLI application includes:

- LangChain agent integration.
- Custom MCP server and tools.
- Ktemia flight search integration.
- Flight-detail retrieval and seller booking options.
- SQLite mock reservation and cancellation.
- Input validation and reliability testing.

A graphical frontend is not included in the current CLI version.

## Author

Abdur Rehman

BS Computer Science# AI Flight Search and Reservation Agent

An AI-powered flight assistant built using **LangChain, Model Context Protocol (MCP), Python, SQLite, and the Ktemia Flight API**.

The agent understands natural-language flight requests, searches flight offers, retrieves flight details, and provides seller booking options. It also includes a separate mock reservation system for demonstrating reservation and cancellation workflows.

## Features

### 1. AI Flight Search
- Understands natural-language flight search requests.
- Supports airport names and IATA codes.
- Converts relative dates such as "tomorrow" into calendar dates.
- Searches real flight offers using the Ktemia API.
- Displays flight information, prices, airlines, and stops.

### 2. Flight Details
- Retrieves additional information about selected flights.
- Displays available seller or booking options.
- Provides booking URLs so users can continue on the seller's website.

### 3. Mock Reservation System
- Uses SQLite for local reservation storage.
- Supports mock flights FL001 and FL002.
- Validates passenger names and email addresses.
- Requires an exact confirmation code before creating a reservation.
- Prevents duplicate active reservations.
- Supports reservation cancellation.
- Restores available seats after cancellation.
- Maintains reservation records after application restarts.

### 4. MCP Integration
- Uses a custom MCP server to expose flight-related tools.
- Connects the MCP server with LangChain.
- Allows the AI agent to call tools based on user requests.

## Technology Stack

- Python
- LangChain
- LangGraph
- Model Context Protocol (MCP)
- Google Gemini
- Ktemia Flight API
- SQLite
- Requests
- Python-dotenv

## Project Structure

```text
flight-agent/
│
├── agent.py
├── flight_server.py
├── client.py
├── test_ktemia.py
├── requirements.txt
├── README.md
├── flightagent_NOTES
├── .env
├── .gitignore
└── flight_reservations.db
```

## Installation

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd flight-agent
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project directory:

```env
GOOGLE_API_KEY=your_google_api_key
KTEMIA_API_KEY=your_ktemia_api_key
```

Never upload API keys or other secrets to GitHub.

### 5. Run the application

```bash
python agent.py
```

## Example Requests

Users can interact with the agent using natural language.

```text
Search flights from Lahore to Dubai tomorrow.
```

```text
Find flights from LHE to DXB on 2026-12-24.
```

```text
Show details for the first flight.
```

```text
I want to reserve mock flight FL001.
```

```text
Cancel reservation RES7.
```

## Architecture

```text
                 User
                   |
                   v
             LangChain Agent
                   |
                   v
                MCP Client
                   |
                   v
              MCP Server
                   |
          +--------+--------+
          |                 |
          v                 v
     Ktemia API         SQLite
          |                 |
          v                 v
    Real Flight Search   Mock Reservations
    Flight Details       Reserve / Cancel
    Seller Booking URLs
```

## Important Limitations

- Ktemia is used for flight search and flight-detail retrieval.
- The application does not directly book real flights.
- It does not hold real seats, issue tickets, or process payments.
- Users must continue through the seller's booking website to complete an actual booking.
- The SQLite reservation system is for mock demonstrations only.
- Flight prices and offers may change.
- API access is subject to Ktemia account limits and availability.

## Security

- API keys are stored in environment variables.
- Passenger email addresses are validated.
- Mock reservations require explicit confirmation.
- Real flight IDs cannot be used in the mock reservation system.

## Project Status

The Python CLI application includes:

- LangChain agent integration.
- Custom MCP server and tools.
- Ktemia flight search integration.
- Flight-detail retrieval and seller booking options.
- SQLite mock reservation and cancellation.
- Input validation and reliability testing.

A graphical frontend is not included in the current CLI version.

## Author

Abdur Rehman

BS Computer Science
