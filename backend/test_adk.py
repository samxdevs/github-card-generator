from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.memory import InMemoryMemoryService
from agent import github_card_agent

session_service = InMemorySessionService()
memory_service = InMemoryMemoryService()

runner = Runner(
    app_name="github_dev_card_generator",
    agent=github_card_agent,
    session_service=session_service,
    memory_service=memory_service
)

for event in runner.run(
    user_id="test_user",
    session_id="test_session",
    new_message="Generate a dev card for torvalds"
):
    print(type(event))
    print(event)
