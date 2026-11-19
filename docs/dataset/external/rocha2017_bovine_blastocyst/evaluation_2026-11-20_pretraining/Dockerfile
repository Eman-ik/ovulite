# The research environment for evaluation_2026-11-20_pretraining (not the application's image). torch is blocked by
# Smart App Control on the development laptop, so the experiment runs here, CPU only, with pinned versions.
FROM python:3.12-slim
RUN pip install --no-cache-dir torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir numpy==2.1.3 scikit-learn==1.5.2 pandas==2.2.3 pillow==11.0.0 timm==1.0.11 huggingface_hub==0.26.2 safetensors==0.4.5 pyyaml==6.0.2
WORKDIR /work
