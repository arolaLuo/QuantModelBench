FROM quantmodelbench-verifier:harbor-v1
COPY . /tests/
RUN chmod -R go-rwx /tests && chmod +x /tests/test.sh
WORKDIR /tests
