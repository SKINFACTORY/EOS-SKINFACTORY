FROM pgvector/pgvector:pg16

COPY --chmod=0755 deploy/compose/postgres/10-create-app-role.sh \
    /docker-entrypoint-initdb.d/10-create-app-role.sh
