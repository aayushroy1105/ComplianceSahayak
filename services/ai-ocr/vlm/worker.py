"""Read package photos with a local vision model. One run per dossier, then exit to free the memory.

stdin:  {"model": "<local model folder>", "images": ["<photo path>", ...]}
stdout: one line, {"answers": [{...} or null, ...]}

Nothing here is trusted as evidence: the AI service accepts a value only if the OCR text holds it.
Runs only with a local model folder; it never downloads.
"""
import json
import os
import re
import sys
import tempfile

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")

LONG_SIDE = 1280
PROMPT = """This is a photo of a packaged product sold in India. Report only what is printed on it.
Reply with one JSON object and nothing else, with exactly these keys:
"product_name": the full name of the commodity itself as printed, including its variety or qualifier words
  (such as type, flavour or grade), without the brand name and without any slogan
"manufacturer": name and full address printed after "Manufactured by" or similar; never a company that only
  markets or imports the product
"mfg_date": date of manufacture or packing as printed
"expiry_date": expiry, use-by or best-before as printed
"mrp": maximum retail price as printed
"net_quantity": net quantity as printed
Use null for anything that is not visible in this photo. Do not guess."""


def parse(text):
    found = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        answer = json.loads(found.group()) if found else None
    except ValueError:
        return None
    return answer if isinstance(answer, dict) else None


def main():
    request = json.load(sys.stdin)
    if not os.path.isfile(os.path.join(request["model"], "config.json")):
        raise SystemExit("model folder has no config.json")

    import mlx.core as mx
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from PIL import Image, ImageOps

    model, processor = load(request["model"])
    prompt = apply_chat_template(processor, model.config, PROMPT, num_images=1)
    answers = []
    with tempfile.TemporaryDirectory() as scratch:
        for number, path in enumerate(request["images"]):
            image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            image.thumbnail((LONG_SIDE, LONG_SIDE))
            small = os.path.join(scratch, f"{number}.png")
            image.save(small)
            result = generate(model, processor, prompt, image=[small], max_tokens=400, temperature=0.0,
                              verbose=False)
            answers.append(parse(result.text))
            mx.clear_cache()
    print(json.dumps({"answers": answers, "peak_memory_gb": round(mx.get_peak_memory() / 1e9, 2)}))


if __name__ == "__main__":
    main()
