"""Baja a modelos/ lo que usa «Quitar fondo»: BiRefNet (MIT), ISNet y SAM 2.1 (Apache-2.0)."""
import hashlib
import urllib.request
from pathlib import Path

FILES = {
    "birefnet.onnx": ("https://huggingface.co/onnx-community/BiRefNet_lite-ONNX/resolve/main/onnx/model_fp16.onnx",
        "d39b897ceb16ae654c1731f3dba0cf9b368d9cae74b5a57459b455cc8bfec402"),
    "isnet.onnx": ("https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
        "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"),
    "vision_encoder.onnx": ("https://huggingface.co/onnx-community/sam2.1-hiera-tiny-ONNX/resolve/main/onnx/vision_encoder.onnx",
        "4f30aacd3aaefbca81a0b7fe4c1fc96345570ea0a6f80ced599493d1b3be2e8c"),
    "vision_encoder.onnx_data": ("https://huggingface.co/onnx-community/sam2.1-hiera-tiny-ONNX/resolve/main/onnx/vision_encoder.onnx_data",
        "e83df9866a5afe68ea7f0f721f18f65137fc3acbf0da1c74e946d363e09c69cc"),
    "prompt_encoder_mask_decoder.onnx": ("https://huggingface.co/onnx-community/sam2.1-hiera-tiny-ONNX/resolve/main/onnx/prompt_encoder_mask_decoder.onnx",
        "874414704c5d686db7d206a35f6e15d26563d50c8c4468fccc6739bd7e491dcf"),
    "prompt_encoder_mask_decoder.onnx_data": ("https://huggingface.co/onnx-community/sam2.1-hiera-tiny-ONNX/resolve/main/onnx/prompt_encoder_mask_decoder.onnx_data",
        "e9874d900dd4134ed60eab1e97910327c2419e0b2954485d8fd6e7f1a1470f47"),
}
folder = Path(__file__).parents[1] / "modelos"
folder.mkdir(exist_ok=True)
for name, (url, sha) in FILES.items():
    target = folder / name
    if not target.exists():
        urllib.request.urlretrieve(url, target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != sha:
        raise SystemExit(f"{name} no es el esperado: bórralo y vuelve a intentar.")
    print("Listo:", name)
