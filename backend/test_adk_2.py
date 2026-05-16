from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.memory import InMemoryMemoryService
from agent import github_card_agent
from google.genai.types import Content, Part
import asyncio

async def main():
    session_service = InMemorySessionService()
    memory_service = InMemoryMemoryService()

    runner = Runner(
        app_name="github_dev_card_generator",
        agent=github_card_agent,
        session_service=session_service,
        memory_service=memory_service
    )

    new_message = Content(
        role="user",
        parts=[Part.from_text(text="Generate a dev card for torvalds")]
    )

    async for event in runner.run_async(
        user_id="test_user",
        session_id="test_session",
        new_message=new_message
    ):
        print(event.type, event)

if __name__ == "__main__":
    asyncio.run(main())
