# Public demo image: mock tools + agent in ONE container, for the live URL (Render).
# Graders do not use this: they run docker-compose.yml, which keeps the two services separate.
# Build context is the repo root:  docker build -f deploy/Dockerfile .
FROM python:3.12-slim
WORKDIR /srv
COPY mock-tools/requirements.txt mock-tools/requirements.txt
COPY agent/requirements.txt agent/requirements.txt
RUN pip install --no-cache-dir -r mock-tools/requirements.txt -r agent/requirements.txt
COPY mock-tools/app.py mock-tools/app.py
COPY mock-tools/data mock-tools/data
COPY agent/app agent/app
COPY deploy/start.sh start.sh
# Inside this container the agent reaches the tools on localhost.
ENV MOCK_TOOLS_URL=http://127.0.0.1:8081 \
    PORT=10000 \
    PYTHONUNBUFFERED=1
EXPOSE 10000
CMD ["sh", "/srv/start.sh"]
