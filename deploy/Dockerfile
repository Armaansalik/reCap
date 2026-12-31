FROM ubuntu:20.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y mininet openvswitch-switch iperf3 \
    iproute2 iputils-ping sudo git make psmisc python3-venv python3-dev gcc
RUN python3 -m venv /root/recap-env && /root/recap-env/bin/pip install \
    "setuptools==57.5.0" wheel pbr
RUN PBR_VERSION=4.34 /root/recap-env/bin/pip install --no-build-isolation \
    ryu==4.34 eventlet==0.30.2 psutil networkx pytest
WORKDIR /opt/recap
CMD ["sh", "-c", "service openvswitch-switch start; sleep infinity"]
