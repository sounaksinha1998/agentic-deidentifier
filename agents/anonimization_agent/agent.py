
import json
import os
import yaml
import logging
from typing import Optional, Any, AsyncGenerator
from collections import defaultdict
from pydantic import Field, BaseModel
from google.genai import types as genai_types

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event

from agents.llm_router import LLMFunctionCallingRouter
from agents.extraction_agent.agent import information_descriptions as extraction_information_descriptions

from config.loader import GEMINI_MODEL

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

prompts_path = "agents/anonimization_agent/prompt.yaml"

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

class FilterDecisionAgent(BaseAgent):
    async def _run_async_impl(self, ctx: InvocationContext):
        decision_output = ctx.session.state.get("extraction_decision", {})
        if isinstance(decision_output, str):
            decision_output = json.loads(decision_output)
        ctx.session.state["anonymization_list"] = decision_output["anonymous"]
        yield Event(
            author=self.name, 
            content=genai_types.Content(
                parts=[genai_types.Part(text=json.dumps(ctx.session.state.get("anonymization_list"), indent=2))]
            )
        )

class AnonymizationInput(BaseModel):
    """Schema for extracted PII fields input."""
    extractions: dict = Field(
        ...,
        description="Dictionary of extracted PII fields and their detected real values."
    )

# class AnonymizationOutput(BaseModel):
#     """Output: Fake replacements for each PII field."""
#     anonymized_candidates: dict = Field(
#         ...,
#         description=(
#             "A dictionary mapping each PII type (e.g., 'full_name', 'address', and more) "
#             "to a list of 3 realistic, type-consistent fake values."
#         ),
#         example={
#             "full_name": ["Liam Carter", "Ethan Moore", "Noah Green"],
#             "address": ["Berlin", "Oslo", "Madrid"]
#         }
#     )

anonymization_agent = LlmAgent(
    name="AnonymizationAgent",
    model=GEMINI_MODEL,
    instruction=(
        "You are an anonymization generator. "
        "Given extracted PII fields and their real values, "
        "generate 3 realistic, type-consistent fake replacements for each field. "
        "Each fake value must preserve format and plausibility "
        "(e.g., names → human names, addresses → real-looking city/country). "
        "Do not include explanations — output only JSON with arrays of fake values for each field."
    ),
    input_schema=AnonymizationInput,
    output_key="anonymized_candidates"
)
