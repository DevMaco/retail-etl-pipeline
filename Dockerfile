FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY etl ./etl
COPY sql ./sql
COPY scripts ./scripts
COPY data ./data
ENTRYPOINT ["python", "-m", "etl.pipeline"]
