
import uuid
import time
import os
import json
import shutil
import glob
import streamlit as st
import asyncio
import markdown, pdfkit

from config.theme import get_header
from config.loader import tmp_path, app_name, GEMINI_API_KEY, GEMINI_MODEL

from tools.document_loader import DocumentLoader
from agents.master_agent.utils import call_agent_async

# config streamlit
st.set_page_config(
    page_title=app_name.capitalize(),
    page_icon="🤖",
    layout="wide"
)

# main application header
st.markdown(
    body=get_header(
        header_text="Agentic AI — Powered PII De-Identification",
        subheader_text="Automatically detect, redact, and anonymize sensitive data with precision and customization — powered by adaptive, autonomous AI agents."
    ), 
    unsafe_allow_html=True
)
st.markdown("---")

# ------------------ session state ------------------
# if "user_id" not in st.session_state:
#     st.session_state.user_id = uuid.uuid4().hex
# if "session_id" not in st.session_state:
#     st.session_state.session_id = uuid.uuid4().hex
if "records" not in st.session_state:
    st.session_state.records = []
if "saved" not in st.session_state:
    st.session_state.saved = False
# if "redacted_text" not in st.session_state:
    # st.session_state.redacted_text = [] # final result
# ------------------ session state ------------------

# -------------------------
# upload document component
# -------------------------
st.markdown(
    body=get_header(
        header_size=1.4,
        subheader_size=0.8,
        text_alignment='left',
        header_text="Upload documents to be redacted here",
        subheader_text="Enables you to upload multiple documents which are to be redacted, deidentified and replaced by anonymous values."
    ), 
    unsafe_allow_html=True
)
col1, col2 = st.columns((2,3))

with col1:
    uploaded_files = st.file_uploader( # allows multiple file upload
        "Upload here",
        type=[
            "pdf", "docx", "doc", "txt",
            "png", "jpg", "jpeg", 
            "xlsx", "xls", "csv",  
            "html", 
            "eml", "msg",
            "json"
        ],
        accept_multiple_files=True,
        key="uploader"
    )

    if st.button("Upload Files"):
        # create upload record
        if uploaded_files:
            if "records" not in st.session_state:
                st.session_state.records = []

            for f in uploaded_files:
                record = {
                    "ID": uuid.uuid4().hex,
                    "Filename": f.name,
                    "Size (KB)": round(len(f.getbuffer()) / 1024, 2),
                    "Uploaded At": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "Type": f.name.split(".")[-1].lower(),
                    "Bytes": f.getbuffer().tobytes(),
                }
                # Avoid duplicates
                if not any(r["Filename"] == record["Filename"] for r in st.session_state.records):
                    st.session_state.records.append(record)
                else: st.warning("Duplicate files are not allowed.")

with col2:
    st.write("File Record")
    if "records" in st.session_state and st.session_state.records:
        delete_target = None

        for idx, rec in enumerate(st.session_state.records):
            cols = st.columns([4, 2, 2, 2])
            cols[0].write(rec["Filename"])
            cols[1].write(f"{rec['Size (KB)']} KB")
            cols[2].write(rec["Uploaded At"])
            if cols[3].button("❌ Delete", key=f"del_{rec['ID']}"):
                delete_target = idx

        # delete from session state
        if delete_target is not None:
            st.session_state.records.pop(idx)
            st.rerun()

        if not st.session_state.saved:
            st.write("Note: Ones files are uploaded for processing you are not allowed to delete them.")
            if st.button("Save Files"):
                for rec in st.session_state.records:
                    save_path = os.path.join(tmp_path, f"{rec['ID']}_{rec['Filename']}")
                    with open(save_path, "wb") as f:
                        f.write(rec["Bytes"])
                st.session_state.saved = True
                st.success(f"Files saved securely to memory.")

                time.sleep(2)

                # reset the session state
                st.session_state.records = []
                st.session_state.saved = False

                st.rerun()

    else:
        st.info("No files uploaded yet.")

# ------------------------
# trigger extraction agent
# ------------------------
st.markdown("---")

st.markdown(
    body=get_header(
        header_size=1.4,
        subheader_size=0.8,
        text_alignment='left',
        header_text="Extract PII information",
        subheader_text="Identify and retrieve personally identifiable or sensitive data"
    ), 
    unsafe_allow_html=True
)

model_origin = st.selectbox("Choose Model Origin", options=['gemini'], key='model_origin', width=200)

# extract and create documents
document_path = os.path.join(tmp_path, "*.pdf") 
output_dir = os.path.join(tmp_path, 'output')
os.makedirs(output_dir, exist_ok=True) # create the output folder if not present

pdf_files = glob.glob(document_path, recursive=False)
st.info(f"{len(pdf_files)} files ready for De-identification.")

if st.button("Start Extraction"):
    for file in pdf_files: # only iterate through pdf files inside the base tmp path
        file_path = os.path.abspath(file)

        # load the document through document loader
        st.info("Document loader initiated...")
        loader = DocumentLoader(
            file_path, model_name=GEMINI_MODEL, api_key=GEMINI_API_KEY, model_provider='gemini'
        )
        docs = loader.load()
        st.success("Documents loaded successfully.")

        if not docs: # skip for empty pdf
            continue    
        
        # create the markdown content
        file_name = os.path.splitext(docs[0].metadata['file_name'])[0]
        page_contents = [
            os.path.splitext(doc.metadata['component_name'])[0]+"\n"+doc.page_content for doc in docs
        ]
        redacted_result = [] # initialize output container

        st.info("Extractions are initiated...")

        for i, page_content in enumerate(page_contents, start=1):
            try:
                redacted_text = asyncio.run(call_agent_async(
                    app_name=app_name, input_text=page_content, user_id=uuid.uuid4().hex, session_id=uuid.uuid4().hex
                ))
                redacted_result.append(redacted_text)
            except Exception as e:
                st.error(f"Error while redaction of {i}-th page")
                continue
        
        # after completion of 
        if redacted_result:
            st.success("Redaction completed successfully.")
            markdown_text = "\n\n".join(redacted_result)

            # save the final markdown to output location
            output_location = os.path.join(output_dir, file_name+".md")
            with open(output_location, 'w+', encoding='utf-8') as f:
                f.write(markdown_text)
        else:
            st.error("Redaction failed. Potential rate limit exceeded.")

        # delete the pdf file 
        if os.path.exists(file_path):
            os.remove(file_path)
            st.rerun()
        else: st.warning(f"File {file_name} already deleted.")

    # update session state
    st.session_state.records = []
    st.session_state.saved = False

    st.rerun()

# if extractions are present then make them downloadable
if "extraction_json" in st.session_state:
    st.write(st.session_state.extraction_json)
    
    st.markdown("<b>Extractions are mapped and downloadable below:</b>", unsafe_allow_html=True)
    json_data = json.dumps(st.session_state.extraction_json, indent=4)
    st.download_button(
        label="Download Extractions",
        data=json_data,
        file_name="data.json",
        mime="application/json"
    )

# ---------------------
# download output files
# ---------------------
output_files = [f for f in os.listdir(output_dir) if os.path.isfile(os.path.join(output_dir, f))]

st.markdown("---")
st.markdown(
    body=get_header(
        header_size=1.4,
        subheader_size=0.8,
        text_alignment='left',
        header_text="Download output files",
        subheader_text="Below are the list of De-identified documents."
    ), 
    unsafe_allow_html=True
)
if not output_files:
    st.info("No files found in the directory.")
else:
    for i, file_name in enumerate(output_files):
        file_path = os.path.join(output_dir, file_name)

        with open(file_path, "rb") as f:
            file_data = f.read()

        col1, col2, col3 = st.columns((2, 2, 1))
        file_components = file_name.split("_")

        col1.markdown(str(i+1)+". "+file_components[0])
        col2.markdown("_".join(file_components[1:]))
        col3.download_button(
            label=f"Download",
            data=file_data,
            file_name=file_name,
            mime="application/pdf" if file_name.endswith(".md") else "application/octet-stream",
        )

st.markdown("---")
if st.button("Clear Output"):
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)

    del st.session_state.extraction_json

    st.rerun()