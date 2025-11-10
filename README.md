# Agentic De-Identifier  
*AI-powered, context-aware data privacy for the modern AI ecosystem.*

---

## Overview  
**Agentic De-Identifier** is an AI-driven privacy solution that intelligently detects, anonymizes, or redacts sensitive information from unstructured data before it reaches downstream AI systems.  

Built using **Large Language Models (LLMs)** and **Google’s Agent Developer Kit (ADK)**, it gives users complete control over which parameters are considered sensitive and dynamically chooses between **anonymization** and **redaction** to ensure privacy without compromising analytical value.  

---

## Key Features  
- **Agentic Intelligence:** LLM-powered agents contextually detect and classify sensitive data.  
- **User-Driven Sensitivity Control:** Users choose which fields or entities are treated as sensitive.  
- **Dynamic Anonymization & Redaction:** The system autonomously decides between anonymizing or redacting each element.  
- **Context-Aware De-Identification:** Preserves semantics and analytical integrity while ensuring privacy.  
- **Analytics-Preserving Privacy:** Keeps data useful for AI, reporting, and analysis.  
- **ADK-Based Integration:** Built using Google’s **Agent Developer Kit** for seamless agent orchestration.  
- **Cloud-Native Deployment:** Fully containerized and deployed on **Google Cloud Run** for auto-scaling and reliability.  

---

## Architecture  
![alt text](<images/De-identifier Architecture.jpg>)

## Run guidelines
Active Cloud Run link: https://agentic-deidentifier-176868653565.asia-south2.run.app

Create a config/.env file and provide the following details:
```bash
GOOGLE_API_KEY=your_google_api_key
OPENAI_API_KEY=your_openai_api_key
PROJECT_ID=your_gcp_project_id
```

```bash
python -m venv .venv
.venv\Scripts\activate

pip install uv
uv sync --no-dev

python -m streamlit run app/main.py
```