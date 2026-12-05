FROM python:3.11-slim

WORKDIR /app

# CPU-only torch first: the default wheel bundles CUDA and makes the image several GB larger.
RUN pip install --no-cache-dir torch==2.14.0 --index-url https://download.pytorch.org/whl/cpu

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Bake the search model (config.SEARCH_MODEL) into the image so a cold start needs no
# download. HF Spaces run the container as uid 1000, so keep the cache outside /root.
ENV HF_HOME=/app/.hf-cache
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('whoiskiwi/bge-large-is-finetuned')"
ENV HF_HUB_OFFLINE=1

# Backend source + the two runtime data files (see .dockerignore for what is left out)
COPY backend/ .

# HuggingFace Spaces requires port 7860
EXPOSE 7860

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
