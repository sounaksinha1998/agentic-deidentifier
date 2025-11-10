
from dotenv import load_dotenv
import os, sys
from google.adk.models.lite_llm import LiteLlm


DOTENV_PATH = "config/.env"

# ---------------------------------------
# loading and initializing app components 
# ---------------------------------------
if not os.path.exists(DOTENV_PATH):
    raise FileNotFoundError(".env file not found. [Required] With model and application credentials.")
try:
    success = load_dotenv(DOTENV_PATH)
    if not success: raise Exception(f"Failed loading .env from location {DOTENV_PATH}.")
except Exception as e: raise Exception(f"Failed loading .env with error message {str(e)}")

# --------------------------------
# Genai models and implementations
# --------------------------------
EMBEDDING_MODEL = "hkunlp/instructor-large"
OPENAI_MODEL = LiteLlm(
    model="meta-llama-3.1-8b-instruct",
    api_base=os.getenv("OPENAI_ENDPOINT"),
    api_key=os.getenv("OPENAI_API_KEY"),
    custom_llm_provider="openai"
)
GEMINI_MODEL = "gemini-2.5-flash-lite"
GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")

# -------------------
# application configs
# -------------------
app_name = "dynamic-deid-app"
user_schema_path = "agents/extraction_agent/schema.json"
tmp_path = "tmpdir"