

from typing_extensions import override
from typing import ClassVar, AsyncGenerator, AsyncContextManager
import logging 
from google.genai import types as genai_types
import json
from dotenv import load_dotenv

from google.adk.events import Event
from google.adk.agents import BaseAgent, LlmAgent, LoopAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext

from tools.text_redaction import RedactionTool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)



# ------------
# master agent
# ------------
class MasterAgent(BaseAgent):
    """
    Master Agent for Document Redaction & Anonymization
    This master agent orchestrates a pipeline of specialized sub-agents and tools designed to redact, de-identify, and anonymize sensitive information from documents.

    Core Responsibilities:
    - Document Loading: Ingests and prepares documents for processing.  
    - Sensitive Information Extraction: Identifies and extracts potentially sensitive or personally identifiable information (PII).  
    - Decision & Action: Determines the appropriate handling strategy (masking or anonymization) and applies it effectively. 
    """

    extraction_agent: BaseAgent
    anonimization_agent: LlmAgent
    # revision_agent: LlmAgent
    decision_agent: BaseAgent
    filter_agent: BaseAgent

    # loop_agent: LoopAgent
    sequential_agent: SequentialAgent

    model_config = {"arbitrary_types_allowed": True, "extra": "allow"}

    def __init__(
        self,
        name: str,
        extraction_agent: BaseAgent,
        decision_agent: BaseAgent,
        anonimization_agent: LlmAgent,
        filter_agent: BaseAgent
        # revision_agent: LlmAgent
    ):
        """
        Initializes the Master Agent.

        Args:
            name: The name of the agent
            extraction_agent: An Agent responsible for extraction of sensitive or personally identifiable information (PII)
            decision_agent: An LlmAgent that determines whether sensitive information should be masked or anonymized
            anonimization_agent: An agent that anonymizes information based on its type
            revision_agent: An LlmAgent that reviews extracted information and identifies any missed sensitive data
        """
        # loop and sequential agents
        # loop_agent = LoopAgent(
        #     name='RevisionExtractionLoop', sub_agents=[revision_agent, extraction_agent], max_iterations=2
        # )
        sequential_agent = SequentialAgent(
            name="DeIdSequence", sub_agents=[decision_agent, filter_agent, anonimization_agent]
        )

        # list of agents for complete de-identification pipeline
        # agents_list = [extraction_agent, loop_agent, sequential_agent]
        agents_list = [extraction_agent, sequential_agent]

        # initialized the list of agents and params to BaseAgent
        # super().__init__(
        #     name=name,
        #     extraction_agent=extraction_agent,
        #     decision_agent=decision_agent,
        #     anonimization_agent=anonimization_agent,
        #     revision_agent=revision_agent,
        #     loop_agent=loop_agent,
        #     sequential_agent=sequential_agent,
        #     sub_agents=agents_list
        # )
        super().__init__(
            name=name,
            extraction_agent=extraction_agent,
            decision_agent=decision_agent,
            filter_agent=filter_agent,
            anonimization_agent=anonimization_agent,
            sequential_agent=sequential_agent,
            sub_agents=agents_list
        )
    
    @override
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        """
        Implements the custom orchestration logic for the de-identification pipeline.
        Uses the instance attributes assigned by Pydantic (e.g., self.document_loader, self.anonymizer).
        """
        # initialize the information extraction
        logger.info(f"Start of information extraction | [{self.name}]")
        async for event in self.extraction_agent.run_async(ctx):
            logger.info(f"Event from extration agent | [{event.model_dump_json(indent=2, exclude_none=True)}]")
            yield event

        # check if information is extracted 
        if 'page_extractions' not in ctx.session.state or not ctx.session.state['page_extractions']:
            logger.error(f"[{self.name}] failed extracting sensitive information/PII. Aborting pipeline.")
            return 
        logger.info(f"[{self.name}] extraction complete.")

        # sequential processing for decision and anonymization
        logger.info(f"[{self.name}] initiating decision and anonymization agent...")
        async for event in self.sequential_agent.run_async(ctx):
            logger.info(
                f"[{self.name}] anonymization decision process: {event.model_dump_json(indent=2, exclude_none=True)}"
            )
            yield event

        # convert anonymized json string to json object
        anonymized_candidates = ctx.session.state.get("anonymized_candidates")
        anonymized_candidates = anonymized_candidates.strip("`").strip()
        if anonymized_candidates.startswith("json"):
            anonymized_candidates = json.loads(anonymized_candidates[4:].strip())

        # tool for redaction and anonymization
        logger.info(f"[{self.name}] initializing redaction tool.")
        try:
            redaction_tool = RedactionTool(
                extraction_output=ctx.session.state.get("page_extractions"), 
                extraction_decision=ctx.session.state.get("extraction_decision"), 
                anonymized_candidates=anonymized_candidates
            )
            redacted_text = redaction_tool.redact_all()
        except Exception as e:
            logger.error(f"[{self.name}] faulty extractions with error {str(e)}. Aborting pipeline.")
            return

        logger.info(f"[{self.name}] redaction pipeline completed.")

        yield Event(
            author=self.name,
            content=genai_types.Content(
                role="assistant",
                parts=[genai_types.Part(text=redacted_text)]
            )
        )
