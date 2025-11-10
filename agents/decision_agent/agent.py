
import json
import os
import yaml
import logging
from typing import Optional, Any, AsyncGenerator
from collections import defaultdict
from pydantic import Field
from google.genai import types as genai_types

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions

from agents.llm_router import LLMFunctionCallingRouter
from agents.extraction_agent.agent import information_descriptions as extraction_information_descriptions


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

prompts_path = "agents/decision_agent/prompt.yaml"

# ----------------
# agent initiation
# ----------------
# load system prompt
if os.path.exists(prompts_path):
    with open(prompts_path, 'r') as f:
        prompts = yaml.unsafe_load(f)
else:
    raise FileNotFoundError(f"Critial Error: Prompts file doesn't exist.")

# define system prompt
system_prompt = prompts['system_prompt']

# --------------
# Decision Agent
# -------------- 
class DecisionAgent(BaseAgent):
    """
    The DecisionAgent evaluates extracted Personally Identifiable Information (PII) from text and determines appropriate privacy-handling actions for each field.
        - Masking: for highly sensitive identifiers that must be completely redacted (e.g., phone numbers, credit card numbers, national IDs, IP addresses, or bank accounts and more).
        - Anonymous: for identity or contextual data that can be replaced with false/fake data (e.g., full names, organizations, locations, or birth dates and more).

    Args:
        name: Name of the Agent
        model_name: LLM model name used for extraction
        model_endpoint: API endpoing of LLM model
        model_origin: Defines the origin of the model openai/gemini
        api_key: API key associated with the model endpoint
    """

    llm_router: Optional[Any] = Field(default=None, exclude=True)
    system_prompt: Optional[str] = Field(default=None, exclude=True)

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
        self.name = name

        # define extraction prompt and tool
        self.system_prompt = system_prompt
    
    def _decode_keys(self, response: dict, tool: dict) -> dict:
        for k in tool["parameters"]["properties"].keys():
            response.setdefault(k, [])
        return response

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        """
        Uses context/document content data to prepare messages and return PII extractions with structured output.
        """
        # collect context
        # context_text = (
        #     ctx.session.state.get("context") or ctx.user_content.parts[0].text or ""
        # )
        context_text = ctx.session.state.get("page_extractions")[0]['extractions']
        # context_json = json.loads(context_text)
        _enum_params = [
            param for param in extraction_information_descriptions.keys() if context_text[param] 
        ]

        # prepare param descriptions
        param_descriptions = {key: extraction_information_descriptions[key] for key in _enum_params}

        # define information descritions
        information_descriptions = {
            "masking": {
                "type": "array",
                "description": f"Fields that must be masked (completely hidden). Choose from the list following fields: {_enum_params}",
                "items": {
                    "type": "string",
                    # "enum": _enum_params
                }
            },
            "anonymous": {
                "type": "array",
                "description": f"Fields that must be anonymized (replaced with fake/false information of similar kind). Choose from the list following fields: {_enum_params}",
                "items": {
                    "type": "string",
                    # "enum": _enum_params
                }
            }
        }
        # define filtered tools
        tool = {
            "name": "decision_identifier",
            "description": "Decide which extracted information fields should be masked or anonymized based on privacy sensitivity.",
            "parameters": {
                "type": "object",
                "properties": information_descriptions,
                "required": list(information_descriptions.keys())
            }
        }

         # initialize message content
        messages = [
            {
                "role": "system", 
                "content": self.system_prompt.format(param_descriptions=param_descriptions)
            },
            {"role": "user", "content": json.dumps(context_text, indent=2)},
        ]
        # fetch response
        try:
            response = self.llm_router.unified_chat_completion(messages, tool)
            response = self._decode_keys(response, tool)
            # function calling event
            yield Event(
                author=self.name,
                content=genai_types.Content(
                    role="system",
                    parts=[genai_types.Part(text=f"[{self.name}] Tool called: {tool['name']} with Response: {response}")]
                )
            )

            # update session state for decision
            processed_output = json.dumps(response, indent=2)
            state_changes = {
                "extraction_decision": processed_output
            }
            actions = EventActions(state_delta=state_changes)
            yield Event(author='agent', actions=actions, content=None)

            # final output event
            yield Event(
                author=self.name,
                content=genai_types.Content(
                    role="assistant",
                    parts=[
                        genai_types.Part(text=processed_output)
                    ]
                )
            )
        except Exception as e:
            # error event
            yield Event(
                author=self.name, 
                content=genai_types.Content(
                    role="system",
                    parts=[genai_types.Part(text=f"[{self.name}] Failed decision in making with error details: {str(e)}")]
                )
            )
