FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt requirements-model.txt ./
# DI modelis (NI-25): torch CPU versija (be CUDA, NFR-44) ir sentence-transformers (NFR-24)
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
    && pip install --no-cache-dir -r requirements.txt -r requirements-model.txt
COPY . .
# /models – tomas, į kurį parsisiunčiamas modelis iš GitHub Releases (NFR-46)
RUN useradd --create-home workshop && install -d -o workshop /models /var/lib/workshop
USER workshop
ENV MODEL_DIR=/models HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
