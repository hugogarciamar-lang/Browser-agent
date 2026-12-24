#Picked a Debian Linux computer inside Docker
FROM debian:bookworm-slim
#Installed chromium, fonts and emoji, curl, without extra recommendations
RUN apt-get update && apt-get install chromium fonts-liberation fonts-noto-color-emoji -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
#Added a user and made it the default
RUN useradd --create-home --shell /bin/bash agent
USER agent
#It runs every time I start a container with docker run. Building only prepares the box, running switches it on.
CMD ["chromium", "--version"]