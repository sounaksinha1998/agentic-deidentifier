

from config.theme import get_header
import streamlit as st
import pandas as pd
import json
import os
from config.loader import user_schema_path 

# load the user configuration file
if os.path.exists(user_schema_path):
    with open(user_schema_path, 'r') as f:
        information_descriptions = json.load(f)
else:
    raise FileNotFoundError(f"Must contain user configurations in path: {user_schema_path}.")


# ----------------------------------------------------------
# set the configurations for de-identification and redaction
# ----------------------------------------------------------
st.set_page_config(
    page_title="AAI-PII-DeId",
    page_icon="🤖",
    layout="wide"
)

# load and display existing user configurations
st.markdown("---")
st.markdown(
    body=get_header(
        header_size=1.4,
        subheader_size=0.8,
        text_alignment='left',
        header_text="De-Identification and redaction configurations",
        subheader_text="Set or customize configurations of your entities for redaction or deidentification."
    ), 
    unsafe_allow_html=True
)
# create table from user configurations
table_data = []
for key, value in information_descriptions.items():
    table_data.append({
        "Field": key,
        "Item Type": value["items"]["type"],
        "Description": value["description"]
    })
df = pd.DataFrame(table_data)

st.markdown("<b>Current configurations</b>", unsafe_allow_html=True)
html_table = df.to_html(escape=False, index=False)

st.markdown(
    f"""
    <div style="overflow-x:auto; overflow-y:auto; max-height:400px; border:1px solid #ccc;">
        {html_table}
    </div>
    """,
    unsafe_allow_html=True
)

# set user configurations
st.markdown("---")
st.markdown(
    body=get_header(
        header_size=1.4,
        subheader_size=0.8,
        text_alignment='left',
        header_text="Create your configurations",
        subheader_text="Write configurations for PII descriptions for extractions."
    ), 
    unsafe_allow_html=True
)


# ----------
# Add Entity
# ----------
st.markdown("<b>ADD ENTITY</b>", unsafe_allow_html=True)
col1, col2, col3 = st.columns((1,1,1))

# entity name
col2.markdown("<b>Entity Name</b>", unsafe_allow_html=True)
add_entity_name = col2.text_input("Enter name here...", key='add_entity_name')
col2.warning("Note: Must not contain any spaces.")

# entity type
col1.markdown("<b>Entity Type</b>", unsafe_allow_html=True)
add_entity_type = col1.selectbox(
    "Choose type", 
    options=[
        "string",
        "number",
        "integer",
        "boolean",
        "object",
        "array"
    ], 
    key="add_entity_type"
)

# entity description
col3.markdown("<b>Entity Description</b>", unsafe_allow_html=True)
add_entity_description = col3.text_area("Write description here...", key='add_entity_description')

if st.button("Add new entity"):
    if (not add_entity_name) or (not add_entity_description):
        st.error("Entity name and description must not be empty.")
    else:
        # create json structure
        entity_data = {
            "type": "array",
            "items": { "type": add_entity_type },
            "description": add_entity_description
        }
        # update to user config JSON schema
        if add_entity_name not in information_descriptions:
            information_descriptions[add_entity_name] = entity_data # add new entity and update user schema
            with open(user_schema_path, "w") as f:
                json.dump(information_descriptions, f, indent=4) 
        else:
            st.error("Error: [NOT ADDED]. Entity already existing. You can edit existing entity below.")

        st.rerun()

# ----------------------
# delete existing entity
# ----------------------
st.markdown("---")
st.markdown("<b>DELETE ENTITY</b>", unsafe_allow_html=True)

col1, _, col2 = st.columns((3,3,1))

delete_entity_name = col1.selectbox(
    "Entity List", 
    options=list(information_descriptions.keys()),
    key="delete_entity"
)
if st.button("Delete entity", ):
    if delete_entity_name not in information_descriptions:
        st.error(f"[ERROR] deleting entity {delete_entity_name}.")
    else:
        del information_descriptions[delete_entity_name] # delete entity and update user schema
        with open(user_schema_path, "w") as f:
            json.dump(information_descriptions, f, indent=4)
    st.rerun()

# -------------------
# edit current entity
# -------------------
st.markdown("---")
st.markdown("<b>EDIT ENTITY</b>", unsafe_allow_html=True)

col1, col2, col3 = st.columns((1,1,2))

edit_entity_name = col1.selectbox(
    "Entity Name", 
    options=list(information_descriptions.keys()),
    key="edit_entity"
)
options = [
    "string",
    "number",
    "integer",
    "boolean",
    "object",
    "array"
]
default_value = information_descriptions[edit_entity_name]["items"]["type"]
edit_entity_type = col2.selectbox(
    "Entity Type",
    options=options,
    index=options.index(default_value) if default_value in options else 0,
    key=f"edit_entity_type_{edit_entity_name}"
)
edit_entity_description = col3.text_area(
    "Entity Description",
    value=information_descriptions[edit_entity_name]["description"],
    key=f"edit_entity_description_{edit_entity_name}"
)
if st.button("Update entity"):
    # create json structure
    entity_data = {
        "type": "array",
        "items": { "type": edit_entity_type},
        "description": edit_entity_description
    }
    information_descriptions[edit_entity_name] = entity_data # rewrite/update existing entity data
    with open(user_schema_path, "w") as f:
        json.dump(information_descriptions, f, indent=4)

    st.rerun()
