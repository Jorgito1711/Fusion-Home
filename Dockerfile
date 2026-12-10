FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
RUN mkdir /data /keys && chown nobody:nogroup /data /keys
ENV FUSION_DATA_DIR=/data FUSION_KEY_DIR=/keys
USER nobody
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
