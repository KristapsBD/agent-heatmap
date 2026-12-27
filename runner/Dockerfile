# One shared base, then one image per setup, so no setup can find another's skills.
FROM node:24-slim AS base
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq make openssl postgresql-client procps python3 ripgrep \
 && rm -rf /var/lib/apt/lists/*
ARG CLAUDE_CODE
RUN npm install -g pnpm@12.8.1 @anthropic-ai/claude-code@${CLAUDE_CODE} && npm cache clean --force
RUN mkdir -p /repo /plugin /home/node/.claude && chown node:node /repo /plugin /home/node/.claude
USER node
WORKDIR /repo
RUN git config --global user.name dev && git config --global user.email dev@example.com \
 && git config --global init.defaultBranch main
COPY --chown=node:node repo/ /repo/
RUN pnpm install --frozen-lockfile && pnpm --filter @procurely/api exec prisma generate

FROM base AS plain
RUN git init -q && git add -A && git commit -qm "Start"

FROM base AS matt
COPY --chown=node:node matt-repo/ /repo/
COPY --chown=node:node matt/ /plugin/
RUN git init -q && git add -A && git commit -qm "Start"

FROM base AS pstack
COPY --chown=node:node pstack/ /plugin/
COPY --chown=node:node pstack-home/ /home/node/.claude/
RUN git init -q && git add -A && git commit -qm "Start"
