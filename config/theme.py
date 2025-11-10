def get_header(
    header_text: str, 
    subheader_text: str, 
    header_size: float=2.4, 
    subheader_size: float=1.1,
    text_alignment: str='center'
):
    return """
    <div style="
        text-align: """+text_alignment+""";
        padding: 1.5rem 0;
        font-family: 'Fira Code', monospace;
    ">
    <h1 style="
        font-size: """+str(header_size)+"""rem;
        margin-bottom: 0.3rem;
        color: #7c4dff;
    ">
        """+header_text+"""
    </h1>
    <p style="
        font-size: """+str(subheader_size)+"""rem;
        color: #888;
        margin: 0;
    ">
        """+subheader_text+"""
    </p>
    </div>
    """
