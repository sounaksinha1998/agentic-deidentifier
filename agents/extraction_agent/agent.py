

import json
import os
import yaml
import logging
from typing import Optional, Any, AsyncGenerator
from pydantic import Field
from collections import defaultdict

from google.genai import types as genai_types

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions

from agents.llm_router import LLMFunctionCallingRouter



logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

user_config_path = "agents/extraction_agent/schema.json"
prompts_path = "agents/extraction_agent/prompt.yaml"

# -----------------
# agent initiations
# -----------------
# initialize information descriptions from config file
information_descriptions = {}
if os.path.exists(user_config_path):
    with open(user_config_path, 'r') as f:
        information_descriptions = json.load(f)
else:
    raise FileNotFoundError(f"Critial Error: User config file doesn't exist.")

# load system prompt
if os.path.exists(prompts_path):
    with open(prompts_path, 'r') as f:
        prompts = yaml.unsafe_load(f)
else:
    raise FileNotFoundError(f"Critial Error: Prompts file doesn't exist.")

# define system prompt
system_prompt = prompts['system_prompt']

# ----------------
# Extraction Agent
# ---------------- 
class ExtractionAgent(BaseAgent):
    """
    The ExtractionAgent extracts and classifies sensitive or personally identifiable information (PII)
    from unstructured text using a function-calling schema

    Args:
        name: Name of the Agent
        model_name: LLM model name used for extraction
        model_endpoint: API endpoing of LLM model
        model_origin: Defines the origin of the model openai/gemini
        api_key: API key associated with the model endpoint
    """

    llm_router: Optional[Any] = Field(default=None, exclude=True)
    extractions: dict = Field(default_factory=dict, exclude=True)
    system_prompt: Optional[str] = Field(default=None, exclude=True)
    tool: Optional[dict] = Field(default=None, exclude=True)

    def __init__(
        self,
        name: str, 
        model_name: str,
        model_endpoint: str=None,
        model_origin: str='gemini', # by default model uses gemini endpoint
        api_key: str=None,
        *args, **kwargs
    ):    
        super().__init__(name=name, *args, **kwargs)

        self.llm_router = LLMFunctionCallingRouter(
            model_name=model_name, model_origin=model_origin, ip_address=model_endpoint, api_key=api_key
        )
        self.extractions = defaultdict(dict)
        self.name = name
        # define extraction prompt and tool
        self.system_prompt = system_prompt
        self.tool = {
            "name": "information_identifier",
            "description": (
                "Extract and classify personally identifiable information (PII) such as name, email, phone number, address, date of birth, and other "
                "sensitive attributes from unstructured text. Returns structured fields with standardized formats for downstream processing or redaction."
            ),
            "parameters": {
                "type": "object",
                "properties": information_descriptions,
                "required": list(information_descriptions.keys())
            }
        }

    def _decode_keys(self, response: dict) -> dict:
        for k in self.tool["parameters"]["properties"].keys():
            response.setdefault(k, [])
        return response

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        """
        Uses context/document content data to prepare messages and return PII extractions with structured output.
        """
        # collect context
        context_text = (
            ctx.session.state.get("context") or ctx.user_content.parts[0].text or ""
        )
        if not context_text:
            logger.warning("No context found in session.state — skipping extraction.")
            context_text = ""
        # initialize message content
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": context_text},
        ]
        # start of extraction event
        yield Event(
            author=self.name, 
            content=genai_types.Content(
                role="system",
                parts=[genai_types.Part(text=f"[{self.name}] Extraction started. Context length = {len(context_text)}")]
            )
        )

        # fetch response
        try:
            response = self.llm_router.unified_chat_completion(messages, self.tool)
            response = self._decode_keys(response)
            # function calling event
            yield Event(
                author=self.name,
                content=genai_types.Content(
                    role="system",
                    parts=[genai_types.Part(text=f"[{self.name}] Tool called: {self.tool['name']} with Response: {response}")]
                )
            )

            # store results per page and content
            idx = ctx.session.state.get("page_index", 0)
            self.extractions[idx] = {"page_content": context_text, "extractions": response}
            processed_output = json.dumps(self.extractions[idx], indent=2)

            # update session state
            page_extractions = ctx.session.state.get("page_extractions", {})
            page_extractions[idx] = json.loads(processed_output) # update the current extractions into session state
            # ctx.session.state["page_extractions"] = page_extractions # update the complete page extractions to session state

            # ctx.session.state["page_index"] = idx + 1 # update new index for next iteration

            # persist to in-memory session service
            # if ctx.session and hasattr(ctx, "session_service") and ctx.session_service:
            #     await ctx.session_service._update_session_state(
            #         ctx.session,
            #         Event(author=self.name, content=genai_types.Content(role="system"))
            #     )

            # prepare state changes as a dictionary
            state_changes = {
                "page_extractions": page_extractions,
                "page_index": idx + 1
            }
            # create event action with state delta
            actions = EventActions(state_delta=state_changes)
            # create event to update the session state    
            yield Event(author="agent", actions=actions, content=None)

            # final output event
            yield Event(
                author=self.name,
                content=genai_types.Content(
                    role="assistant",
                    parts=[
                        genai_types.Part(
                            text=processed_output
                        )
                    ]
                )
            )
        except Exception as e:
            # error event
            yield Event(
                author=self.name, 
                content=genai_types.Content(
                    role="system",
                    parts=[genai_types.Part(text=f"[{self.name}] Failed extraction with error details: {str(e)}")]
                )
            )
