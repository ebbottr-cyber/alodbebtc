FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN install -d -o 10001 -g 10001 -m 0700 /app/var
COPY alodbebtc /app/alodbebtc
COPY etre /app/etre
COPY settings.toml /app/settings.toml
RUN chmod -R a+rX /app/alodbebtc /app/etre /app/settings.toml
USER 10001:10001
RUN python -m alodbebtc --check
EXPOSE 3000
CMD ["python", "-m", "alodbebtc", "--host", "0.0.0.0", "--port", "3000"]
