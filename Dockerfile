FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
EXPOSE 8001 8080 8002
CMD ["sh", "-c", "python3 signup-incentive-app/app.py & node handoff-control-tower/server.js & python3 eligibility-screener-api/server.py & wait -n"]
