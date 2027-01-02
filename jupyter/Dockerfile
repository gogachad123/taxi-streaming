FROM jupyter/base-notebook:python-3.11

USER root

RUN pip install --no-cache-dir \
    clickhouse-connect==0.8.3 \
    pandas==2.2.2 \
    matplotlib==3.8.4 \
    seaborn==0.13.2 \
    plotly==5.22.0 \
    python-dotenv==1.0.1

USER ${NB_UID}

WORKDIR /home/jovyan/work