FROM python:3.11-slim

WORKDIR /app
COPY sdk/requirements.txt ./sdk/requirements.txt
RUN pip install --no-cache-dir -r sdk/requirements.txt

COPY sdk/ ./sdk/
COPY gateway/ ./gateway/

ENV PORT=8787
EXPOSE 8787

CMD ["python", "gateway/relay_server.py"]
