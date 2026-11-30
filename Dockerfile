FROM python:3.12-slim
WORKDIR /app
RUN useradd --system --uid 10001 dnsproxy   # nu rulam ca root
COPY dnsproxy ./dnsproxy
COPY blocklists ./blocklists
USER dnsproxy
EXPOSE 5353/udp 5353/tcp 8080/tcp
CMD ["python", "-m", "dnsproxy", "--listen-host", "0.0.0.0", "--web-host", "0.0.0.0"]
