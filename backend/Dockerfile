FROM python:3.12.8-slim
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend /app/backend
COPY db /app/db
COPY scripts/start-api.sh /app/start-api.sh
RUN sed -i 's/\r$//' /app/start-api.sh && useradd --create-home swarhaq && mkdir /app/evidence && chown -R swarhaq /app
ENV EVIDENCE_DIR=/app/evidence
USER swarhaq
EXPOSE 8000
CMD ["sh", "/app/start-api.sh"]
