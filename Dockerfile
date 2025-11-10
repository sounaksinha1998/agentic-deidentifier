# ---------- Base Stage ----------
FROM python:3.11-slim AS base

# Install uv (super-fast Python package manager)
RUN pip install --no-cache-dir uv

# Set working directory
WORKDIR /app

# Copy project files (only pyproject first for caching)
COPY pyproject.toml uv.lock ./

# Install dependencies (no dev, frozen for reproducibility)
RUN uv sync --frozen --no-dev

# Copy remaining source code
COPY . .

# Streamlit will listen on Cloud Run's port (8080)
ENV PORT=8080
EXPOSE 8080

# Disable Streamlit telemetry
ENV STREAMLIT_TELEMETRY=0

# Prevent Streamlit from trying to open a browser
ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

# Set entrypoint
CMD ["uv", "run", "python", "-m", "streamlit", "run", "app/main.py", "--server.port=8080", "--server.address=0.0.0.0"]