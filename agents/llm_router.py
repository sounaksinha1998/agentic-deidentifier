
from typing import List, Dict 
import json
import re
from openai import OpenAI
from tenacity import retry, wait_random_exponential, stop_after_attempt
from google import genai

class LLMFunctionCallingRouter:
    def __init__(
        self, 
        model_name: str,
        model_origin: str,
        ip_address: str = None,
        api_key: str = None
    ):
        self.model_name: str = model_name
        self.model_origin: str = model_origin
        self.model_dispatch: Dict[str: function] = {
            'gemini': self.gemini_chat_completion,
            'openai': self.openai_chat_completion,
        }

        # openai specific params
        self.ip_address = ip_address
        self.api_key = api_key

        self.temperature = 0

    def get_openai_client( # client initialization
        self, 
        ip_address: str, api_key: str
    ):
        return OpenAI(base_url=ip_address, api_key=api_key)

    # ----------------
    # Gemini 2.0 Flash
    # ----------------
    def map_openai_to_gemini_messages(self, openai_messages: List[Dict]) -> List[genai.types.Content]:
        contents = [] # initialize gemini message container
        for msg in openai_messages:
            # define role 
            role='user' if msg['role'] in ('system','user') else 'assistant'
            parts = []
            # text content
            if isinstance(msg['content'], str):
                parts.append( 
                    genai.types.Part(text=msg['content']) # system prompt/context
                )
            elif isinstance(msg['content'], list):
                for item in msg['content']:
                    if item.get('type') == 'text': # textual content
                        parts.append(genai.types.Part(text=item['text']))
                    elif item.get('type') == 'image_url': # inline b64 image
                        url=item['image_url']['url']
                        if url.startswith('data:image/'):
                            mime_type, b64_data = url.split(';base64,')
                            parts.append(
                                genai.types.Part(
                                    inline_data=genai.types.Blob(
                                        mime_type=mime_type.replace("data:", ""),
                                        data=b64_data.strip()
                                    )
                                )
                            )
                    else: # external url
                        parts.append(genai.types.Part(file_data=genai.types.FileData(file_uri=url)))
            # append to contents 
            contents.append(genai.types.Content(role=role, parts=parts))
        return contents

    def gemini_chat_completion(self, messages: List[Dict], set_light_values_declaration: List[Dict]=None) -> dict:
        config=None # declare model config 

        # google gemini client and tool declaration
        client = genai.Client()

        if set_light_values_declaration:
            tools = genai.types.Tool(function_declarations=[set_light_values_declaration]) 
            config = genai.types.GenerateContentConfig(tools=[tools])
            # config = glm.GenerateContentConfig(tools=tools)

        # user messages
        contents = self.map_openai_to_gemini_messages(openai_messages=messages)
        # send request with function declaration
        response = client.models.generate_content(
            model=self.model_name, contents=contents, config=config
        )

        # # prioritize function call first then text scrapping
        # if hasattr(response, "candidates") and response.candidates:
        #     parts = response.candidates[0].content.parts
        #     for part in parts:
        #         if hasattr(part, "function_call"):
        #             fn_call = part.function_call
        #             if hasattr(fn_call, "args"):
        #                 return fn_call.args

        # # post-process gemini response
        # if not response.text:
        #     return {}

        # clean_text = response.text.strip("`").strip()
        # if clean_text.startswith("json"):
        #     clean_text = clean_text[4:].strip()

        # return json.loads(clean_text)

        # prioritize functioncall first
        if hasattr(response, "candidates") and response.candidates:
            parts = response.candidates[0].content.parts
            for part in parts:
                if hasattr(part, "function_call"):
                    fn_call = part.function_call
                    args = getattr(fn_call, "args", None)
                    if args:
                        # Handle both string & dict forms safely
                        if isinstance(args, str):
                            args = args.strip()
                            if args:
                                try:
                                    return json.loads(args)
                                except json.JSONDecodeError:
                                    return {"raw_args": args}
                        elif isinstance(args, dict):
                            return args

        # fallback to text
        text = getattr(response, "text", "")
        if not text or not text.strip():
            return {}

        clean_text = text.strip("`").strip()
        if clean_text.startswith("json"):
            clean_text = clean_text[4:].strip()

        try:
            return json.loads(clean_text)
        except json.JSONDecodeError:
            return {}

    # -------
    # Open-AI 
    # -------
    def fix_llama_arrays(self, obj):
        for k, v in obj.items():
            if isinstance(v, str) and v.strip().startswith('['):
                try:
                    obj[k] = json.loads(re.sub("'", '"', v))
                except json.JSONDecodeError:
                    pass
        return obj

    def openai_chat_completion(self, messages, tool):
        if (not self.ip_address) or (not self.api_key):
            raise ValueError(
                "Missing IP-Address/URL or Api Key. For Open-AI endpoint required to provide ip_address/url and api_key."
            )
        # initialize a new openai client on function call
        client = self.get_openai_client(ip_address=self.ip_address, api_key=self.api_key)
        try:
            resp = client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                tools=[{'type': 'function', 'function': tool}], # supports list of tools
                tool_choice=None,
                temperature=self.temperature
            )
            return self.fix_llama_arrays(
                json.loads(resp.choices[0].message.tool_calls[0].function.arguments)
            )
        except Exception as e:
            print(f"Incomplete response. Error details: {e}")

    def unified_chat_completion(self, messages, tool):
        if self.model_origin not in self.model_dispatch: # check for valid model
            raise ValueError(
                "Model origin not recognized. Please enter one of the following valid origins: ['gemini']."
            )
        else:
            return self.model_dispatch[self.model_origin](messages, tool)
