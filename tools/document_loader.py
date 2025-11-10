
import os
import shutil
import yaml
import fitz
from tqdm import tqdm
import base64
import logging
from collections import defaultdict
import asyncio
from tqdm.asyncio import tqdm_asyncio
from concurrent.futures import ThreadPoolExecutor
import google.generativeai as genai
from langchain.schema import Document

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

system_prompt = defaultdict()

# ------------------------
# multimodal system prompt
# ------------------------
system_prompt['gemini'] = """You are provided with an image of a document page. Your goal is to extract and reconstruct the textual and structural content present in the image.
Guidelines for extraction:
  - Read and interpret the text content; do not output bounding boxes or coordinates.
  - Represent the extracted content in structured markdown format.
    * Use '#' for main headers, '##' for subheaders.
    * Preserve paragraphs as plain text blocks.
    * Represent tables using proper HTML tags: <table>, <tr>, <th>, <td>.
    * For any embedded images, add a descriptive caption under a header.
  - Do not include any bounding box, coordinate, or positional data in the output.
  - Maintain the original logical reading order and structure of the document.
"""

class DocumentLoader:
    def __init__(
        self, 
        file_path: str, model_name: str, api_key: str=None, model_provider: str = 'gemini'
    ):
        # file extension
        self.file_path = file_path
        file_ext = os.path.splitext(self.file_path)[-1]
        if  file_ext not in [".pdf"]:
            raise ValueError(f"Invalid file extension '{file_ext}'. Supported formats: ['.pdf'].")
        
        self.tmppath = "./tmp"
        # model selection for extraction
        if model_provider == "gemini":
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel(model_name=model_name)
        else:
            raise Exception(f"Unsupported model provider: {model_provider}")

        # export path for image files
        self.tmppath = os.path.join(
            self.tmppath, os.path.splitext(os.path.basename(self.file_path))[0]
        )

    def encode_image(self, image_path):
        with open(image_path, "rb") as img_file:
            img_bytes = img_file.read()
            return base64.b64encode(img_bytes).decode("utf-8")
        
    def pdf2image(self, ):
        DPI = 300 # dots per inch
        zoom = DPI/72
        matrix = fitz.Matrix(zoom, zoom)

        pdf_doc = fitz.open(self.file_path)

        for page_no in range(0, len(pdf_doc)):
            page = pdf_doc.load_page(page_no) 
            pix = page.get_pixmap(matrix=matrix) 
            output_filename = f"page_{page_no + 1}.png"
            pix.save(os.path.join(self.tmppath, output_filename))

    def image_extraction(self, ):
        docs = [] # initialize document placeholder

        for filename in tqdm(os.listdir(self.tmppath), desc='Extracting'):
            img_path = os.path.join(self.tmppath, filename)
            if os.path.isfile(img_path):
                base64_image = self.encode_image(img_path)

                messages = [
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": system_prompt["gemini"]
                            },
                            {
                                "inline_data": {"mime_type": "image/png", "data": base64_image}
                            },
                        ],
                    }
                ]
                response = self.model.generate_content(messages)
                docs.append(
                    Document(
                        page_content=response.text,
                        metadata={
                            'source': self.file_path, 
                            'file_name': os.path.basename(self.file_path),
                            'component_type': 'image',
                            'component_name': os.path.basename(img_path) 
                        }
                    )
                )
                logger.info(f"Document: {self.file_path} & Page: {filename} loaded and extracted.")

        return docs

    def load(self, ):
        os.makedirs(self.tmppath, exist_ok=True)

        # convert pdf into page images and create documents
        self.pdf2image()
        docs = self.image_extraction()

        if os.path.exists(self.tmppath):
            shutil.rmtree(self.tmppath)

        return docs

    async def image_extraction_async(self, ):
        # async 
        loop = asyncio.get_event_loop()
        executor = ThreadPoolExecutor()
        # document init
        docs = []
        file_names = os.listdir(self.tmppath)

        async def process_image(file_name):
            img_path = os.path.join(self.tmppath, file_name)

            try:
                if await loop.run_in_executor(executor, os.path.isfile, img_path):
                    base64_image = await loop.run_in_executor(executor, self.encode_image, img_path)
                    messages = [
                        {
                            "role": "user",
                            "parts": [
                                {
                                    "text": system_prompt["gemini"]
                                },
                                {
                                    "inline_data": {"mime_type": "image/png", "data": base64_image}
                                },
                            ],
                        }
                    ]
                    # wrapping model api call in executor 
                    response = await loop.run_in_executor(executor, self.model.generate_content, messages)

                    # create document
                    doc = Document(
                        page_content=response.text,
                        metadata={
                            'source': self.file_path, 
                            'file_name': os.path.basename(self.file_path),
                            'component_type': 'image',
                            'component_name': os.path.basename(img_path) 
                        }
                    )

                    logger.info(f"Document: {self.file_path} & Page: {file_name} loaded and extracted.")

                    return doc # return after successful extraction
            except Exception as e:
                logger.info(f"Failed loading and extracting document: {self.file_path} & Page: {file_name}.")
            return None

        # create image processing tasks concurrently
        tasks = [process_image(filename) for filename in file_names]
        for res in await tqdm_asyncio.gather(*tasks, desc="Extracting images"):
            if res:
                docs.append(res) # append valid res to doc list

        return docs

    async def load_async(self, ):
        os.makedirs(self.tmppath, exist_ok=True)

        # convert pdf into page images and create documents
        self.pdf2image()
        docs = await self.image_extraction_async()

        if os.path.exists(self.tmppath):
            shutil.rmtree(self.tmppath)

        return docs