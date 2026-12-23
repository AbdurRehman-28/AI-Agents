import asyncio

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


server_params = StdioServerParameters(
    command="python",
    args=["flight_server.py"],
)


async def main():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:

            await session.initialize()

            tools = await session.list_tools()

            print("Available tools:")
            for tool in tools.tools:
                print("-", tool.name)

            result = await session.call_tool(
                "search_flights",
                {
                    "origin": "LHE",
                    "destination": "DXB",
                    "date": "2026-10-20"
                }
            )

            print("\nResult:")
            print(result)

            reservation = await session.call_tool(
    		"reserve_flight",
    		{
        	    "flight_id": "FL001",
       		    "passenger_name": "Test User",
        	    "passenger_email": "test@example.com"
    		}
      	    )
            print("\nReservation")
            print(reservation)

            cancellation = await session.call_tool(
          	 "cancel_reservation",
                 {
                 	"reservation_id": "RES001"
    		 }
	    )

            print("\nCancellation:")
            print(cancellation)





if __name__ == "__main__":
    asyncio.run(main())
