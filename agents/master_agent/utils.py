
import logging 
import json
from google.genai import types as genai_types

from google.adk.sessions import InMemorySessionService
from google.adk.runners import Runner

from agents.extraction_agent.agent import ExtractionAgent
from agents.decision_agent.agent import DecisionAgent
from agents.anonimization_agent.agent import anonymization_agent, FilterDecisionAgent
from agents.master_agent.agent import MasterAgent

from config.loader import GEMINI_MODEL


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# -----------------------
# initiate all the agents
# -----------------------
extraction_agent = ExtractionAgent(
    name="TestExtractionAgent", model_name=GEMINI_MODEL
)
decision_agent = DecisionAgent(
    name="DecisionAgent", model_name=GEMINI_MODEL
)
filter_agent = FilterDecisionAgent(name="FilterDecisionAgent")

master_agent = MasterAgent(
    name="MasterAgent",
    extraction_agent=extraction_agent,
    decision_agent=decision_agent,
    filter_agent=filter_agent,
    anonimization_agent=anonymization_agent
)

# ---------------------------
# setup agent session and run
# ---------------------------
async def setup_session_and_runner(app_name: str, user_id: str, session_id: str):
    session_service = InMemorySessionService()

    session = await session_service.get_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id
    )
    if not session:
        session = await session_service.create_session(
            app_name=app_name, 
            user_id=user_id,
            session_id=session_id,
            state=""
        )
    logger.info(f"Initial session state: {session.state}")
    runner = Runner(
        agent=master_agent,
        app_name=app_name,
        session_service=session_service
    )
    return session_service, runner

async def call_agent_async(app_name, input_text: str, user_id: str, session_id: str):
    """
    Sends a new text to the agent (overwriting the initial one if needed)
    and runs the workflow.
    """
    session_service, runner = await setup_session_and_runner(app_name, user_id, session_id)
    current_session = await session_service.get_session(
        app_name=app_name,
        user_id=user_id, 
        session_id=session_id
    )
    if not current_session:
        logger.error("Session not found.")
        return

    try:
        # assign user input and initiate master agent
        current_session.state["input_text"] = input_text
        content = genai_types.Content(role='user', parts=[genai_types.Part(text=current_session.state.get("input_text"))])
        events = runner.run_async(user_id=user_id, session_id=session_id, new_message=content)

        async for event in events:
            if event.is_final_response() and event.content and event.content.parts:
                logger.info(f"Potential final response from [{event.author}]: {event.content.parts[0].text}")
                final_response = event.content.parts[0].text

        final_session = await session_service.get_session(app_name=app_name, user_id=user_id, session_id=session_id)

        print("Final Session State:")
        print(json.dumps(final_session.state, indent=2))
        print("--------------\n")

        logger.info("De-Identification complete.")
        return final_response
    except Exception as e:
        logger.error(f"De-Identification failed with error {str(e)}.")
