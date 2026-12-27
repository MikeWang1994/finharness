FROM python:3.12-slim

WORKDIR /w

COPY pyproject.toml ./
COPY finharness ./finharness
RUN pip install --no-cache-dir .

COPY . .

ENTRYPOINT ["finharness"]
