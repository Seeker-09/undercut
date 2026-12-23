# One command reproduces the page (README *Run it*): it pulls the race, checks its hashes, plays
# every call out again and compares the bytes with site/data/.
FROM rust:1-slim-trixie AS engine
WORKDIR /undercut
COPY rust-toolchain.toml Cargo.toml Cargo.lock ./
COPY .cargo .cargo
COPY crates crates
COPY xtask xtask
RUN cargo build --release --locked -p undercut-cli

FROM ghcr.io/astral-sh/uv:python3.13-trixie-slim
WORKDIR /undercut
COPY . .
COPY --from=engine /undercut/target/release/undercut /usr/local/bin/undercut
ENV UNDERCUT_ENGINE=/usr/local/bin/undercut
RUN uv --directory fit sync --locked --no-dev
ENTRYPOINT ["uv", "--directory", "fit", "run", "--no-sync", "python", "-m", "undercut_fit"]
CMD ["replay"]
